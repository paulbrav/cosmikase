# Pop!_OS 26 workstation setup

Cosmikase begins after the first login to a Pop!_OS 26.04 x86_64 installation.
A successful run gives the ordinary account a working public toolchain and
keeps the OS responsible for drivers, updates, power and authentication.

## Installation contract

1. Use system Python 3.12+ and a standard-library CLI. Bash locates the launcher.
   Strict TOML describes named resources. Development dependencies stay outside
   the released archive.
2. Keep the package baseline small. Choose tools and preferences separately.
   Shell and COSMIC settings are three literal files with exclusive publication.
   Existing user settings and symlinks must survive.
3. Show additions, reuse, conflicts, privileges, persistent repositories and
   likely service changes before applying. Keep plans, local preflight and
   inventory offline. Check network reachability after consent.
4. Give APT the minimum required privilege. Use signed channels, verified
   archives and per-user Flatpaks. Do not replace unapproved existing providers.
   Verify core tools before installing optional GUI applications.
5. Remember the accepted selection privately. Stop on failure, recheck the
   actual machine on retry and verify the whole selection. Detect a command
   missing in the next login and give a recovery action.
6. Keep plugins, private preferences, account enrollment, remote compute and
   data recovery separate. Never remove an unselected resource.

## Release acceptance

Build and test the actual archive, check the documentation and run the
[guest rehearsals](testing.md). Include a fresh installed VM, interrupted
setup, repeat verification after reboot, a representative project build,
and a second run with existing edits. Review the same candidate independently
before publishing. Keep the Pop 24 tree available to legacy checkouts and
preserve the user's working machine.

Hardware and private data recovery have their own [migration checklist](migration.md).
A machine passing package checks alone is insufficient evidence for a disk change.
