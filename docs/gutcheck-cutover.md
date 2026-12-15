# GutCheck position and web access

GutCheck sends this box's position marker. LINCOT does not run on AryaOS. The marker uses the same UID as the prior LINCOT marker. The box sends the marker to COTBridge on localhost. COTBridge then uses the site output that you set.

## Open the web UI

Read the marker remarks in TAK. Open the `https://<hostname>.local/` address shown there. If the name does not work, use the IP address shown in the same remarks. The address comes from the box and can change when its name or network address changes. Do not use a saved address without checking it. If your browser does not trust the certificate, stop and ask your administrator. Do not bypass the warning. The marker does not contain a password.

You can replace the default remarks with `REMARKS_EXTRA` in `/etc/default/gutcheck`. Your text then replaces the web UI instructions. Do not put a password in remarks.

## Set a fixed position

GutCheck first uses a valid, recent gpsd fix. If there is no fix, it uses `STATIC_LAT` and `STATIC_LON` when both are set. If neither is valid, it sends no position marker. To keep the static position even when gpsd has a fix, set `POSITION_FIXED=1`. Use decimal degrees. Set both values. Confirm that the marker shows the position you set before you use it.

Set `POSITION_ENABLED=0` to stop the position output. This does not stop GutCheck's other checks. Restart `gutcheck.service` after a change. Check `aryaos-health --json` for the local queue status. An active unit or a queued marker does not prove that TAK received it. Check the marker at the approved destination.

## Optional link discovery and detail

Discovery is off by default. Set `DISCOVERY_ENABLED=1` and `DISCOVERY_INTERFACE=<trusted-interface>` to select a trusted link. Keep discovery off on untrusted networks.

Rich capability and health detail is off by default. Get a client certificate, private key, and trusted server CA from the TAK administrator. Confirm that the `gutcheck` service can read them. Set `PYTAK_TLS_CLIENT_CERT`, `PYTAK_TLS_CLIENT_KEY`, and `PYTAK_TLS_CLIENT_CAFILE` to their paths in `/etc/aryaos/aryaos-config.txt`. Set `PYTAK_TLS_SERVER_EXPECTED_HOSTNAME` if the approved host requires a separate certificate name. Keep certificate and hostname verification enabled. Set `POSITION_DETAIL_ENABLED=1` only after approving a separate TLS destination. Set `POSITION_DETAIL_COT_URL=tls://<approved-host>:<port>` and set `POSITION_DETAIL_APPROVED_URL` to the same URL. Never use the local COTBridge ingress as the detail destination. Restart `gutcheck.service` after changing these settings. A failed detail connection does not stop ordinary position. Check the detail lane status and journal for errors. The detail lane retries connection failures every 30 seconds. Fix missing identity or trust settings, then restart the service. Check receipt at the approved destination. Local queue status does not prove receipt.

## Upgrade and rollback

An upgrade copies the prior UID, position settings, on/off choice and custom remarks into GutCheck. It stores a root-only snapshot under `/var/lib/aryaos/gutcheck-migration`. It then stops and masks LINCOT. Do not remove the snapshot until the destination receipt and rollback test pass. An authorized administrator can use `aryaos-gutcheck-rollback` when a saved LINCOT publisher exists. The tool restores the saved LINCOT service state and conffile, the prior GutCheck conffile when one existed, and the previous service inventory (including its absence). It does not undo every unrelated setting changed during the upgrade. It cannot restore LINCOT on a new image that never installed it. Check the same UID at the approved destination after rollback. A successful service start alone is not proof of receipt.
