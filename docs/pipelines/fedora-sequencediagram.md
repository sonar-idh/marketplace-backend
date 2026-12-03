# Sequence Diagram NiFi-Fedora
```mermaid
sequenceDiagram
    autonumber
    participant nifi as NiFi DMP
    participant fedora as Fedora

    Note over nifi: Source change detected, compute SHA-256 of the shard

    Note over nifi,fedora: Hash check (only if the shard has a manifest entry)
    nifi->> nifi: Compare new hash with stored hash in manifest
    Note over nifi: Equal: skip upload, stop

    Note over nifi,fedora: New or changed shard
    nifi->> fedora: Upload shard (HTTP API, PUT with Digest header)
    fedora-->>nifi: HTTP status

    nifi->> fedora: Read back digest (HTTP API, HEAD with Want-Digest)
    fedora-->>nifi: Digest header
    Note over nifi: Digest equals local hash: update manifest, continue to transformation
```
