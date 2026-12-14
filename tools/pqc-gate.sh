#!/usr/bin/env bash
# Read-only AryaOS PQC release probe. Requires a pre-pinned SSH host key.
set -u
usage() {
    echo 'Usage: pqc-gate.sh --host HOST --user USER --known-hosts FILE --identity KEY [--host-key-alias ALIAS] [--strict-cert]' >&2
    exit 2
}
host='' user='' pin='' key='' alias='' strict=0
while (($#)); do
    case "$1" in
        --host|--user|--known-hosts|--identity|--host-key-alias)
            (($# >= 2)) || usage
            case "$1" in
                --host) host=$2;; --user) user=$2;; --known-hosts) pin=$2;;
                --identity) key=$2;; --host-key-alias) alias=$2;;
            esac
            shift 2;;
        --strict-cert) strict=1; shift;;
        *) usage;;
    esac
done
[[ -n $host && -n $user && -s $pin && -f $key ]] || usage
[[ -n $alias ]] || alias=$host
# No arbitrary ssh options or remote commands from caller input.
[[ $host =~ ^[a-zA-Z0-9.:-]+$ && $alias =~ ^[a-zA-Z0-9.:-]+$ && $user =~ ^[a-zA-Z0-9_-]+$ ]] || usage
fail=0
scratch=$(mktemp -d) || exit 2
trap 'rm -rf -- "$scratch"' EXIT
if timeout 12 ssh -vv -F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=yes \
    -o "UserKnownHostsFile=$pin" -o "HostKeyAlias=$alias" -o ControlMaster=no \
    -o ControlPath=none -o ConnectTimeout=5 -o ConnectionAttempts=1 \
    -o KexAlgorithms=mlkem768x25519-sha256 -i "$key" \
    -p 22 "${user}@${host}" true >"$scratch/ssh" 2>&1 &&
    grep -Eq '^debug1: Host .* is known and matches the .* host key\.' "$scratch/ssh" &&
    grep -Eq '^debug1: kex: algorithm: mlkem768x25519-sha256\r?$' "$scratch/ssh"; then
    echo 'PASS ssh: pinned host negotiated mlkem768x25519-sha256'
else
    echo 'FAIL ssh: pinned host did not complete an authenticated hybrid connection'
    fail=1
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
    if timeout 12 openssl s_client -connect "${host}:443" -noservername \
        "-tls${version}" </dev/null >"$scratch/tls-old" 2>&1 &&
        grep -Eq '^[[:space:]]*(Protocol[[:space:]]*:|Protocol version:)[[:space:]]*TLSv1(\.[012])?([[:space:]]|$)' "$scratch/tls-old" &&
        ! grep -Eq 'Cipher[[:space:]]*:[[:space:]]*(0000|NONE)' "$scratch/tls-old"; then
        echo "FAIL tls-floor: TLS ${version} accepted"
        fail=1
    else
        echo "PASS tls-floor: TLS ${version} rejected"
    fi
done
# Certificate inspection is independent of the forced-hybrid handshake:
# a classical-only peer can still present a certificate for inspection.
if timeout 12 openssl s_client -connect "${host}:443" -noservername \
    -tls1_3 -showcerts </dev/null >"$scratch/leaf" 2>&1 &&
    openssl x509 -noout -text <"$scratch/leaf" >"$scratch/cert" 2>/dev/null; then
    if grep -Eq 'Public Key Algorithm: id-ecPublicKey' "$scratch/cert" &&
        grep -Eq 'Public-Key: \(([0-9]+) bit\)' "$scratch/cert"; then
        bits=$(sed -n 's/.*Public-Key: (\([0-9]*\) bit).*/\1/p' "$scratch/cert" | head -1)
        if ((bits >= 384)); then
            echo "PASS cert: EC ${bits}-bit leaf"
        elif ((strict)); then
            echo "FAIL cert: EC ${bits}-bit leaf below P-384"; fail=1
        else
            echo "WARN cert: EC ${bits}-bit leaf below P-384 (#345 pending)"
        fi
    elif grep -Eq 'Public Key Algorithm: rsaEncryption' "$scratch/cert"; then
        if ((strict)); then
            echo 'FAIL cert: RSA leaf (#345 pending)'; fail=1
        else
            echo 'WARN cert: RSA leaf (#345 pending)'
        fi
    else
        echo 'FAIL cert: unknown leaf key algorithm'; fail=1
    fi
else
    echo 'FAIL cert: no parseable leaf certificate'; fail=1
fi
exit "$fail"
