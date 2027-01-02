# Working here

- A bug or logic gap you find on the way (a false BLOCKED, a selftest miss, a save the map misreads): fix it in the same session, with a
  test, and say so at the end. Don't ask first and don't only report it. (Noah, 2027-01-01)
- After a change to the logic, run `nix run .#test-silksong -- real` too: `nix flake check` can't see the kept saves. Run
  `python3 tests/snapshot.py` before it, so the newest saves of every Steam account are in.
