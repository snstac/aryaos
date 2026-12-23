#!/usr/bin/env bash
# Read-only AryaOS PQC release probe. Requires a pre-pinned SSH host key.
set -u
usage() {
    echo 'Usage: pqc-gate.sh --host HOST --user USER --known-hosts FILE --identity KEY --image-commit SHA --image-ref REF --artifact-sha256 SHA256 --build-id ID --artifact-file ARCHIVE --image-info JSON --flash-record JSON --probe-mode exact-image|temporary-config [--host-key-alias ALIAS] [--strict-cert]' >&2
    exit 2
}
host='' user='' pin='' key='' alias='' strict=0 expected_commit='' expected_ref=''
artifact_sha256='' build_id='' probe_mode='' artifact_file='' image_info='' flash_record=''
while (($#)); do
    case "$1" in
        --host|--user|--known-hosts|--identity|--host-key-alias|--image-commit|--image-ref|--artifact-sha256|--build-id|--probe-mode|--artifact-file|--image-info|--flash-record)
            (($# >= 2)) || usage
            case "$1" in
                --host) host=$2;; --user) user=$2;; --known-hosts) pin=$2;;
                --identity) key=$2;; --host-key-alias) alias=$2;;
                --image-commit) expected_commit=$2;; --image-ref) expected_ref=$2;;
                --artifact-sha256) artifact_sha256=$2;; --build-id) build_id=$2;;
                --probe-mode) probe_mode=$2;;
                --artifact-file) artifact_file=$2;; --image-info) image_info=$2;;
                --flash-record) flash_record=$2;;
            esac
            shift 2;;
        --strict-cert) strict=1; shift;;
        *) usage;;
    esac
done
[[ -n $host && -n $user && -s $pin && -f $key && $expected_commit =~ ^[0-9a-f]{40}$ && -n $expected_ref && $artifact_sha256 =~ ^[0-9a-f]{64}$ && $build_id =~ ^[a-zA-Z0-9._+-]+$ ]] || usage
[[ $probe_mode == exact-image || $probe_mode == temporary-config ]] || usage
[[ -n $alias ]] || alias=$host
# No arbitrary ssh options or remote commands from caller input.
[[ $host =~ ^[a-zA-Z0-9.:-]+$ && $alias =~ ^[a-zA-Z0-9.:-]+$ && $user =~ ^[a-zA-Z0-9_-]+$ && $expected_ref =~ ^[a-zA-Z0-9._/+\-]+$ ]] || usage
# A qualifying receipt requires independently retained release metadata, archive
# bytes, and the flash operator's record; caller-supplied labels alone never pass.
if [[ $probe_mode == exact-image ]]; then
    [[ -f $artifact_file && -f $image_info && -f $flash_record ]] || {
        echo 'FAIL artifact: archive, release metadata, or flash record missing'; exit 1;
    }
    if ! python3 - "$artifact_file" "$image_info" "$flash_record" \
        "$artifact_sha256" "$build_id" "$expected_commit" "$expected_ref" <<'PY'
import hashlib
import json
import os
import sys

archive, info_path, flash_path, digest, build_id, commit, ref = sys.argv[1:]
try:
    with open(info_path, encoding='utf-8') as source:
        info = json.load(source)
    with open(flash_path, encoding='utf-8') as source:
        flash = json.load(source)
    h = hashlib.sha256()
    with open(archive, 'rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    valid = (info['schema'] == 1 and info['tag'] == build_id
             and info['image_name'] == os.path.basename(archive)
             and info['xz_size'] == os.stat(archive).st_size
             and info['xz_sha256'] == digest == h.hexdigest()
             and info['image_commit'] == commit
             and info['image_ref'] == ref
             and flash['artifact_sha256'] == digest
             and flash['build_id'] == build_id
             and flash['image_commit'] == commit
             and flash['image_ref'] == ref)
except (OSError, ValueError, TypeError, KeyError):
    valid = False
sys.exit(0 if valid else 1)
PY
    then
        echo 'FAIL artifact: measured archive, release metadata, and flash record disagree'
        exit 1
    fi
fi
fail=0
scratch=$(umask 077; mktemp -d "${TMPDIR:-/tmp}/pqc-gate.XXXXXXXX") || exit 2
trap 'rm -rf -- "$scratch"' EXIT
# OpenSSH tokenizes and expands known-hosts paths. Never pass the caller's path.
[[ $scratch =~ ^/[a-zA-Z0-9._/-]+$ ]] || { echo 'FAIL ssh: unsafe scratch path'; exit 2; }
cp -- "$pin" "$scratch/known_hosts" || exit 2
chmod 600 "$scratch/known_hosts" || exit 2
# OpenSSH reparses IdentityFile as an option; stage the key at a literal path.
cp -- "$key" "$scratch/identity" || exit 2
chmod 600 "$scratch/identity" || exit 2
ssh_opts=(-vv -F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=yes
    -o "UserKnownHostsFile=$scratch/known_hosts" -o GlobalKnownHostsFile=/dev/null
    -o PreferredAuthentications=publickey -o PubkeyAuthentication=yes
    -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no
    -o GSSAPIAuthentication=no -o IdentitiesOnly=yes -o IdentityAgent=none
    -o "IdentityFile=$scratch/identity" -o CertificateFile=none -o UpdateHostKeys=no
    -o CheckHostIP=no -o "HostKeyAlias=$alias" -o ControlMaster=no
    -o ControlPath=none -o ConnectTimeout=5 -o ConnectionAttempts=1)
# Verify the default negotiation: forcing hybrid would hide server preference.
if timeout 12 ssh "${ssh_opts[@]}" -p 22 "${user}@${host}" cat /etc/aryaos/image-commit \
    </dev/null >"$scratch/ssh" 2>"$scratch/ssh-debug" &&
    tr -d '\r' <"$scratch/ssh-debug" >"$scratch/ssh-clean" &&
    grep -Eq '^debug1: Host .* is known and matches the .* host key\.$' "$scratch/ssh-clean" &&
    [[ $(grep -m1 '^debug1: kex: algorithm:' "$scratch/ssh-clean") == 'debug1: kex: algorithm: mlkem768x25519-sha256' ]]; then
    echo 'PASS ssh: staged pin authenticated; first default KEX mlkem768x25519-sha256'
else
    echo 'FAIL ssh: pin/authentication or first default hybrid KEX failed; no TLS probes run'
    exit 1
fi
printf '%s %s\n' "$expected_commit" "$expected_ref" >"$scratch/expected-stamp"
if cmp -s "$scratch/expected-stamp" "$scratch/ssh"; then
    echo "PASS image: full stamp commit $expected_commit ref $expected_ref"
else
    echo 'FAIL image: full flashed image stamp differs from expected release; no TLS probes run'
    exit 1
fi
# The live peer's first server KEXINIT proposal proves running order;
# sshd -T alone reads disk and can disagree with an un-reloaded listener.
server_first_kex=$(awk '/^debug2: peer server KEXINIT proposal$/ {
    if (getline && /^debug2: KEX algorithms: /) {
        sub(/^debug2: KEX algorithms: /, ""); split($0, kex, ","); print kex[1]
    }
    exit
}' "$scratch/ssh-clean")
if [[ $server_first_kex != mlkem768x25519-sha256 ]]; then
    echo 'FAIL ssh-server: running listener did not propose hybrid KEX first; no TLS probes run'
    exit 1
fi
echo 'PASS ssh-server: running listener proposed mlkem768x25519-sha256 first'
# sudo -S consumes the operator's stdin, never a password in argv or output.
if timeout 12 ssh "${ssh_opts[@]}" -p 22 "${user}@${host}" \
    "sudo -S -p '' /usr/sbin/sshd -T" <&0 >"$scratch/sshd-config" 2>"$scratch/sshd-error" &&
    [[ $(grep -m1 '^kexalgorithms ' "$scratch/sshd-config") == 'kexalgorithms mlkem768x25519-sha256'* ]] &&
    [[ $(grep -m1 '^kexalgorithms ' "$scratch/sshd-config" | cut -d' ' -f2 | cut -d, -f1) == mlkem768x25519-sha256 ]]; then
    echo 'PASS ssh-daemon: effective first KexAlgorithms entry is mlkem768x25519-sha256'
else
    echo 'FAIL ssh-daemon: effective first KexAlgorithms entry not verified; no TLS probes run'
    exit 1
fi
# s_client may return zero even when the peer sends no usable certificate;
# require the TLS version, selected group and a parseable leaf separately.
if timeout 12 openssl s_client -connect "${host}:443" -noservername \
    -tls1_3 -groups X25519MLKEM768 -showcerts </dev/null >"$scratch/tls" 2>&1 &&
    grep -Eq '^[[:space:]]*(Protocol[[:space:]]*:|Protocol version:)[[:space:]]*TLSv1\.3' "$scratch/tls" &&
    grep -Eq '((Server|Peer) Temp Key:|Negotiated TLS1\.3 group:)[[:space:]]*X25519MLKEM768([,[:space:]]|$)' "$scratch/tls"; then
    echo 'PASS tls-hybrid: TLSv1.3 X25519MLKEM768 negotiated'
else
    echo 'FAIL tls-hybrid: TLSv1.3 X25519MLKEM768 not negotiated'
    fail=1
fi
for version in 1_2 1_1 1; do
    # OpenSSL 3.x otherwise refuses legacy cipher suites locally before the peer
    # has a chance to reject the protocol. A failed connection is not evidence.
    if [[ $version == 1_2 ]]; then
        timeout 12 openssl s_client -connect "${host}:443" -noservername \
            "-tls${version}" </dev/null >"$scratch/tls-old" 2>&1
    else
        timeout 12 openssl s_client -connect "${host}:443" -noservername \
            "-tls${version}" -cipher 'DEFAULT:@SECLEVEL=0' \
            </dev/null >"$scratch/tls-old" 2>&1
    fi
    if grep -Eq '^[[:space:]]*(Protocol[[:space:]]*:|Protocol version:)[[:space:]]*TLSv1(\.[012])?([[:space:]]|$)' "$scratch/tls-old" &&
        grep -Eq 'Cipher[[:space:]]*:[[:space:]]*[^[:space:]]+' "$scratch/tls-old" &&
        ! grep -Eq 'Cipher[[:space:]]*:[[:space:]]*(0000|NONE|\(NONE\))([[:space:]]|$)' "$scratch/tls-old"; then
        echo "FAIL tls-floor: TLS ${version} accepted"
        fail=1
    elif grep -Eiq '(^|[[:space:]])(tlsv1 )?alert protocol version|alert number 70' "$scratch/tls-old"; then
        echo "PASS tls-floor: TLS ${version} rejected by peer"
    else
        echo "FAIL tls-floor: TLS ${version} inconclusive (no verified peer rejection)"
        fail=1
    fi
done
# Certificate inspection is independent of the forced-hybrid handshake:
# a classical-only peer can still present a certificate for inspection.
if timeout 12 openssl s_client -connect "${host}:443" -noservername \
    -tls1_3 -showcerts </dev/null >"$scratch/leaf" 2>&1 &&
    openssl x509 -noout -text <"$scratch/leaf" >"$scratch/cert" 2>/dev/null; then
    if grep -Eq 'Public Key Algorithm: id-ecPublicKey' "$scratch/cert" &&
        grep -Eq 'Public-Key: \(([0-9]+) bit\)' "$scratch/cert"; then
        curve=$(sed -n 's/^[[:space:]]*ASN1 OID: //p' "$scratch/cert" | head -1)
        if [[ $curve == secp384r1 || $curve == secp521r1 ]]; then
            echo "PASS cert: EC ${curve} leaf"
        elif ((strict)); then
            echo "FAIL cert: EC ${curve:-unknown} leaf is not NIST P-384 or P-521"; fail=1
        else
            echo "WARN cert: EC ${curve:-unknown} leaf is not NIST P-384 or P-521 (certificate migration pending)"
        fi
    elif grep -Eq 'Public Key Algorithm: rsaEncryption' "$scratch/cert"; then
        if ((strict)); then
            echo 'FAIL cert: RSA leaf (certificate migration pending)'; fail=1
        else
            echo 'WARN cert: RSA leaf (certificate migration pending)'
        fi
    else
        echo 'FAIL cert: unknown leaf key algorithm'; fail=1
    fi
else
    echo 'FAIL cert: no parseable leaf certificate'; fail=1
fi
if ((fail == 0)); then
    if [[ $probe_mode == exact-image ]]; then
        printf 'RECEIPT PASS exact-image artifact_sha256=%s build_id=%s image_commit=%s image_ref=%s\n' \
            "$artifact_sha256" "$build_id" "$expected_commit" "$expected_ref"
    else
        printf 'RECEIPT NON-QUALIFYING temporary-config artifact_sha256=%s build_id=%s image_commit=%s image_ref=%s\n' \
            "$artifact_sha256" "$build_id" "$expected_commit" "$expected_ref"
    fi
else
    printf 'RECEIPT FAIL probe_mode=%s artifact_sha256=%s build_id=%s image_commit=%s image_ref=%s\n' \
        "$probe_mode" "$artifact_sha256" "$build_id" "$expected_commit" "$expected_ref"
fi
exit "$fail"
