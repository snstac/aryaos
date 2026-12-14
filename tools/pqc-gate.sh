#!/usr/bin/env bash
# Read-only AryaOS PQC release probe. Requires a pre-pinned SSH host key.
set -u
usage() {
    echo 'Usage: pqc-gate.sh --host HOST --user USER --known-hosts FILE --identity KEY --image-commit SHA --image-ref REF [--host-key-alias ALIAS] [--strict-cert]' >&2
    exit 2
}
host='' user='' pin='' key='' alias='' strict=0 expected_commit='' expected_ref=''
while (($#)); do
    case "$1" in
        --host|--user|--known-hosts|--identity|--host-key-alias|--image-commit|--image-ref)
            (($# >= 2)) || usage
            case "$1" in
                --host) host=$2;; --user) user=$2;; --known-hosts) pin=$2;;
                --identity) key=$2;; --host-key-alias) alias=$2;;
                --image-commit) expected_commit=$2;; --image-ref) expected_ref=$2;;
            esac
            shift 2;;
        --strict-cert) strict=1; shift;;
        *) usage;;
    esac
done
[[ -n $host && -n $user && -s $pin && -f $key && $expected_commit =~ ^[0-9a-f]{40}$ && -n $expected_ref ]] || usage
[[ -n $alias ]] || alias=$host
# No arbitrary ssh options or remote commands from caller input.
[[ $host =~ ^[a-zA-Z0-9.:-]+$ && $alias =~ ^[a-zA-Z0-9.:-]+$ && $user =~ ^[a-zA-Z0-9_-]+$ && $expected_ref =~ ^[a-zA-Z0-9._/-]+$ ]] || usage
fail=0
scratch=$(mktemp -d) || exit 2
trap 'rm -rf -- "$scratch"' EXIT
# Verify the default negotiation: forcing hybrid would hide server preference.
# No SSH configuration, ambient agent, global pin store, or credential fallback.
if timeout 12 ssh -vv -F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=yes \
    -o "UserKnownHostsFile=$pin" -o GlobalKnownHostsFile=/dev/null \
    -o IdentitiesOnly=yes -o IdentityAgent=none -o UpdateHostKeys=no \
    -o CheckHostIP=no -o "HostKeyAlias=$alias" -o ControlMaster=no \
    -o ControlPath=none -o ConnectTimeout=5 -o ConnectionAttempts=1 \
    -i "$key" -p 22 "${user}@${host}" cat /etc/aryaos/image-commit \
    >"$scratch/ssh" 2>"$scratch/ssh-debug" &&
    tr -d '\r' <"$scratch/ssh-debug" >"$scratch/ssh-clean" &&
    grep -Eq '^debug1: Host .* is known and matches the .* host key\.$' "$scratch/ssh-clean" &&
    grep -Eq '^debug1: kex: algorithm: mlkem768x25519-sha256$' "$scratch/ssh-clean"; then
    echo 'PASS ssh: exclusively pinned host authenticated; default KEX mlkem768x25519-sha256'
else
    echo 'FAIL ssh: pin/authentication or default hybrid KEX failed; no TLS probes run'
    exit 1
fi
read -r stamp_commit stamp_ref stamp_extra <"$scratch/ssh"
if [[ $stamp_commit == "$expected_commit" && $stamp_ref == "$expected_ref" && -z $stamp_extra ]]; then
    echo "PASS image: commit $stamp_commit ref $stamp_ref"
else
    echo 'FAIL image: flashed image commit/ref differs from expected release; no TLS probes run'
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
exit "$fail"
