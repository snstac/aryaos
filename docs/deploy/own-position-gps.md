# Own position and GPS

AryaOS can send its own position to TAK in every device role. `gpsd` reads the GNSS receiver. GutCheck sends the position marker through COTBridge. The marker does not set your TAK client's own position.

The `cotbridge`, `gutcheck`, and `gpsd` services run in every role, including `relay`. GutCheck sends a marker only when it has a valid GPS fix or a valid static position.

## Connect a receiver

Connect a `gpsd`-supported GNSS receiver and give it a clear view of the sky. Check that gpsd reports a `TPV` with latitude and longitude.

```bash
systemctl status gpsd gutcheck
GPSD_JSON="$(timeout 6 gpspipe -w -n 6)"
printf '%s\n' "$GPSD_JSON"
```

The marker remarks show the box's current web UI address. Open that HTTPS address to see the box and change its settings. Do not bypass a browser trust warning.

## Use a static position

Set `STATIC_LAT` and `STATIC_LON` in `/etc/default/gutcheck` to use a fallback when GPS has no fix. Set `POSITION_FIXED=1` to use those coordinates even when GPS has a fix. Restart `gutcheck.service` after you make a change. See [GutCheck position and web access](../gutcheck-cutover.md) for the on/off setting, discovery, detail, and rollback steps.

## Check delivery

Check the service and position. Check the local queue state with `aryaos-health --json`. Check for the marker at the approved TAK destination. An active service does not prove that the box has a fix. A marker queued on the box does not prove that TAK received it.

## Related

- [Offline backpack](./offline-backpack.md)
- [Device roles](../config/device-roles.md)
- [Glossary](../reference/glossary.md)
