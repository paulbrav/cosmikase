# Cosmikase development

Read docs/design.md and docs/plan.md before changing ownership. This is one Pop!_OS 26.04 amd64 workstation recipe. The user-approved Python redesign supersedes the old chezmoi hook architecture.

- Keep src/cosmikase directly runnable with system Python and the standard library. Use strict TOML, one provider per resource and no global apply. Bash is only for entry points and test harnesses.
- Use make check for Python tests, Ruff, ty and ShellCheck. Use make plugins-test for the independent Rust workspace. Exercise privileged operations only in a disposable guest. Never run install as a test on a workstation.
- Keep plan and inventory offline and read-only. Fail closed on malformed input, provider errors and user file conflicts. Never remove unselected resources. Pair install steps with verification and recovery instructions.
- Never commit private identifiers, credentials, inventory exports, logs or personal tooling. Keep the historical guides as references. Make focused imperative commits.
