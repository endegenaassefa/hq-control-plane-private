# Unattended writes to approved host folders

## Objective

Allow a project to run unattended scripts that write to its owner-approved host directories. Preserve the existing hard denies and control-plane protections in force for the entire lifetime of each process.

## Acceptance criteria

1. Remove exactly the five ask entries in the owner request. Keep the seven retained entries in ask. Compare the complete deny array with its pre-change value.
2. Preserve the two existing, exactly matched wrappers and the 20 GB disk floor. A direct write inside a listed external folder receives auto_approve. An unapproved Windows-user write receives allow so the built-in policy decides.
3. The command feature defaults off. A project-writable manifest alone cannot authorize a new host capability. For an opted-in and owner-approved project, expose just the approved host folders for unattended writes through the terminal sandbox. Keep the direct host bypass denied for other executables.
4. Test hook decisions for the destructive commands, protected paths, installer bans, disk floor, nested arguments and wrapper exceptions. Test actual subprocess access using disposable approved and unapproved canaries, and prove a child process is constrained too. Check protected real paths only as hook input strings.
5. Update customize-program, run the complete verifier, record actual outputs and commit the HQ changes. The external settings file requires a backup and separate read-back validation.

## Host touchpoints

The existing settings.json, pre_tool_guard.py, customize-program skill, setup verifier, disposable test directories, the owner-approved settings source and the project-specific Antigravity session. No global write grant for a project folder and no access to protected host data.

## Non-goals

General unattended execution as unrestricted WSL root. Changing existing deny rules. Enabling the flag on an existing project without owner authorization.

## Verification

Run /root/hq/_shared/bin/verify-hq-setup.sh. Compare before/after deny arrays, exercise the installed hook with real-shaped input, and exercise the actual kernel-enforced write boundary. Include the version, exit code, check count and commit in the result. A hook JSON decision alone cannot establish subprocess isolation.
