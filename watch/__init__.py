"""Keeping it right (B89; SPEC "Keeping it right"; DECISIONS 2026-12-02 v3.4).

Everything here runs behind the site and changes nothing a visitor downloads:
- when.py: does tonight's run need to go ahead? (today's data may already be live)
- live.py: when the live data.json was made.
- nights.py: every night's files kept on the `nights` branch, and read back.
"""
