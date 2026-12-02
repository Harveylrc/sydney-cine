"""Every venue group's reader, by the scraper it checks (B89)."""

from watch.readers import event, hoyts, orpheum, palace, reading, ritz, small

READERS = {
    "ritz": ritz.read,
    "hoyts": hoyts.read,
    "palace": palace.read,
    "orpheum": orpheum.read,
    "golden_age": small.read_golden_age,
    "roseville": small.read_roseville,
    "event": event.read,
    "glenbrook": small.read_glenbrook,
    "mount_vic_flicks": small.read_mvf,
    "govindas": small.read_govindas,
    "reading": reading.read,
}
