# Security

This community candidate is a monitoring and offline topology-planning tool. It does not import operational VPN, SSH, reverse-tunnel, routing, firewall or vault code. It does not change server state. The route planner accepts abstract topology only; exports are simulations, not executable network configuration. Configure only endpoints you own or are authorized to monitor.

Do not expose reports as a public web service. They contain configured addresses and timestamps. Do not commit target files, databases, logs or credentials. Verify config permissions and host access controls for persistent deployment. For vulnerabilities, prefer a private GitHub security advisory once enabled rather than publishing exploit details or sensitive data in a public issue.

The candidate has unit and local integration tests, not an independent penetration test. No guarantee of security is offered.
