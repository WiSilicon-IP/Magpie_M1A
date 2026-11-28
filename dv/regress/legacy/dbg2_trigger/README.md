# Debug trigger residual coverage

Derived from the legacy debug trigger DMI regression. Exercises execution,
load and store triggers, suppression after resume, and all four slots.
Checks debug-port WARL writes and unsupported abstract register access.
Runs M-mode trigger CSR instructions and checks architectural readback.
PASS requires all self-checks to succeed under VCS.
