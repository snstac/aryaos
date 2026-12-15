// Exact position-service block from cockpit-aryaos #24 c39451997a66f5478f7d9f7c3495b60a8b4787d6.
const DEFAULT_SERVICES = ["cotbridge", "adsbcot", "dronecot", "gutcheck", "readsb"];
function getKey(text, key) {
    const m = text.match(new RegExp("^" + key + "=(.*)$", "m"));
    if (!m) return null;
    return m[1].replace(/^["']|["']$/g, "");
}
function serviceList(text) {
    const raw = getKey(text || "", "AOS_SERVICES");
    if (!raw) return DEFAULT_SERVICES;
    return raw.trim().split(/\s+/);
}
// A plugin upgrade can precede the overlay upgrade. Without an explicit
// inventory, inspect the manager instead of assuming the new publisher exists.
function resolvedServiceList(text) {
    if (getKey(text || "", "AOS_SERVICES")) return Promise.resolve(serviceList(text));
    const units = ["gutcheck", "lincot"];
    const inspect = (unit) => Promise.all([
        cockpit.spawn(["systemctl", "show", "-p", "LoadState", "--value", unit + ".service"],
            { superuser: "try", err: "message" }).then((s) => s.trim() === "loaded", () => false),
        cockpit.spawn(["systemctl", "is-active", unit + ".service"],
            { superuser: "try", err: "message" }).then((s) => s.trim() === "active", () => false),
    ]);
    return Promise.all(units.map(inspect)).then(([gutcheck, legacy]) => {
        const selected = gutcheck[1] ? "gutcheck" : legacy[1] ? "lincot" :
            gutcheck[0] ? "gutcheck" : legacy[0] ? "lincot" : null;
        return DEFAULT_SERVICES.filter((unit) => unit !== "gutcheck").concat(selected ? [selected] : []);
    });
}
