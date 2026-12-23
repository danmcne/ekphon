# Ekphon: instructions for Claude and Codex

**Aim** Make a standard notation for prosody that people can read and write by hand. Book reading is one application.

**Layout**
- `SPEC.md` the notation; `ROADMAP.md` the stages, gates and open problems; `CHANGELOG.md` what changed in each version;
  `design/` prior art, other languages, the WordVoice prototype; `tests/cases.md` readings the notation must express;
  `takes/` the recording sheet and the five test recordings.
- Treat all tracked files and Git metadata as public. Check for personal details before committing.
  Ask before using a contributor's name or email, including in the licence and Git metadata.
- The README describes the present state. Record notable changes under Unreleased in the changelog.
- Keep local instructions and collaboration notes in the ignored `.agents/` directory. Read
  `.agents/working-notes.md` if present and retain it. Once a discussion is settled, put the results in the
  project documents and remove the discussion unless asked to keep it.

**Rules**
- Create only the files the work needs. No copies such as `-v2`, `-draft`, `.bak`: git keeps old versions. Probes,
  scratch scripts and run logs go in a temporary directory outside the repository and are removed.
- Check the local limits and ledger before hand-marking readings. If unavailable, ask first.
- Only the five banana recordings may be published as examples. Describe the speaker as American and no more
  closely. Keep other audio, including derived clips and cloned voices, private. Follow the source restrictions
  in `.agents/working-notes.md` before cloning a voice.
- Ask before installing software, downloading resources or making paid model calls.
- Every non-trivial check is seen to fail once on a small deliberate break before it counts.
- One assistant builds, the other checks; the checker prepares its test material blind.
- Obtain explicit permission to commit and to push.
