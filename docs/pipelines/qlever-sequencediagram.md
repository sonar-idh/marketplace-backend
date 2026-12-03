# Sequence Diagram NiFi-Qlever 
```mermaid
sequenceDiagram
    autonumber
    participant nifi as NiFi DMP
    participant qlever as Qlever Server

    Note over nifi,qlever: Ongoing: after each transformation
    nifi->> qlever: Send transformed data (PutSFTP)
    qlever-->>nifi: exit code

    Note over nifi,qlever: Day of data update
    nifi->> qlever: Index command for nightly build (ssh, SSH key)
    qlever-->>nifi: exit code
    Note over qlever: Nightly build: qlever index over the uploaded data

    nifi->> qlever: Insert HNA ontology (HTTP API, SPARQL Update)
    qlever-->>nifi: HTTP status

    nifi->> qlever: Rebuild index (HTTP API, rebuild-index --restart-when-finished)
    qlever-->>nifi: HTTP status

```