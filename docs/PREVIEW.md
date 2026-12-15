# Development preview / Vista previa

`0.4.0-alpha.1` contains the standalone account core but does not enable multiuser HTTP authentication or administration. It retains HTTP Basic authentication and the existing streaming engine. Do not rely on it for account isolation. Production remains 0.3.2. The explicitly named development branch can publish only versioned prerelease images after the full security gate; pull requests cannot publish. Existing tags are immutable by CI policy. Never run two instances sharing the same bridge, port or Shield capture. No npm dependencies introduced.
