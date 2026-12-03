# NiFi pipeline overview and stages

NiFi orchestrates the whole pipeline. Data sources, Fedora and Qlever are external systems that NiFi calls. 

Details of the Data Archiving: see [Fedora Sequencediagram](fedora-sequencediagram.md). 

Details of the QLever steps: see [QLever Sequencediagram](./qlever-sequencediagram.md).

## Overview

```mermaid
flowchart LR
    s1[1. Source change detection] --> s2[2. Hash check and upload to Fedora]
    s2 --> s3[3. Transformation]
    s3 --> s4[4. Indexing in Qlever]
```

Every stage ends in a failure path (retry or alert) that is not repeated in the overview.

## 1. Source change detection

Runs on a schedule. Decides whether anything changed at the source.

```mermaid
flowchart TD
    poll([Polling schedule]) --> fetch[Fetch source state:<br/>modified-since query, or dump Last-Modified / size / ETag]
    fetch --> changed{Updated since<br/>last run?}
    changed -->|yes| next([Go to 2. Hash check and upload])
    changed -.->|no| stop([No update, stop])
    changed -.->|source unreachable| fail([Failure: retry or alert])
```

## 2. Hash check and upload to Fedora

For dumps: hash each shard and compare with the manifest. For SRU: a record key store maps each record to its shard, so only shards containing changed or deleted records are rebuilt and re-uploaded, not every shard.

```mermaid
flowchart TD
    kind{SRU or dump?}
    kind -->|dump| hash[Compute SHA-256 of each shard]
    kind -->|SRU| rec[Hash each fetched record]
    rec --> rk{Record in key store?<br/>hash equal?}
    keystore[(Record key store:<br/>record ID to shard + record hash)] -.-> rk
    rk -.->|hash equal: unchanged| rskip([Skip record])
    rk -->|new record| assign[Assign to a shard,<br/>e.g. current open shard]
    rk -->|hash differs: updated| lookup[Look up shard in key store]
    rk -->|deleted at source| lookupdel[Look up shard in key store]
    assign --> dirty[Mark shard dirty,<br/>update key store]
    lookup --> dirty
    lookupdel --> dirty
    dirty --> rebuildshard[Rebuild only dirty shards<br/>from their records]
    rebuildshard --> hash

    hash --> check{New hash vs<br/>stored hash in manifest}
    manifest[(Manifest:<br/>shard to SHA-256 from Fedora)] -.-> check

    check -->|no entry: new shard| put[PUT to Fedora with Digest header]
    check -->|hashes differ: content changed| put
    check -.->|hashes equal: content unchanged,<br/>even if the source date changed| skip([Skip, no upload])

    put --> verify{Digest read back from Fedora<br/>equals local hash?}
    verify -->|yes| update[Update manifest]
    update --> next([Go to 3. Transformation])
    verify -->|no| fail([Failure: retry or alert])
```

Deletes (not drawn above): a deleted dump shard is removed from Fedora and from the manifest, then goes to stage 3. For SRU, a deleted record is removed from the key store and only its shard is rebuilt (the shard is deleted from Fedora only if it becomes empty).

## 3. Transformation

Decides when to transform, then runs the existing K10Plus pipeline.

```mermaid
flowchart TD
    start([From 2. Hash check and upload]) --> when{Start transformation now?}
    when -->|now| transform[Data Transformation to RDF in .ttl]
    when -->|deferred| queue[Queue for next window] --> transform
    transform --> shacl{SHACL valid?}
    shacl -->|yes| send[Send transformed data to Qlever server<br/>PutSFTP]
    shacl -->|no| fail([Failure: retry or alert])
    send --> next([Go to 4. Indexing])
```

## 4. Indexing in Qlever

Runs on a schedule. Rebuilds the index when there is new data.

```mermaid
flowchart TD
    sched([Indexing schedule]) --> new{New transformed data?}
    new -.->|no| stop([No indexing needed])
    new -->|yes| when{Index on the same night?}
    when -->|now| index[Nightly qlever index<br/>ssh]
    when -->|later| wait[Wait for next night] --> index
    index --> onto[Insert HNA ontology<br/>SPARQL Update]
    onto --> rebuild[Rebuild index<br/>HTTP API, --restart-when-finished]
    rebuild --> done([Qlever server restarted])
```

Legend: diamonds are decisions with labelled exits, rectangles are NiFi steps, cylinders are data stores, rounded boxes are start/end points, dashed edges are reads, no-ops or errors.

## Full pipeline (all stages together)

```mermaid
flowchart TD
    fail([Failure: retry or alert])

    subgraph SourceSys[Source]
        src[(SRU endpoint / dump)]
    end

    subgraph NiFi[NiFi orchestrator]

        subgraph S1[1. Source change detection]
            poll([Polling schedule]) --> fetch[Fetch source state:<br/>modified-since query, or dump Last-Modified / size / ETag]
            fetch --> changed{Updated since<br/>last run?}
            changed -.->|no| noChange([No update, stop])
            changed -.->|source unreachable| fail
            changed -->|yes| kind{SRU or dump?}
        end

        subgraph S2[2. Hash check and upload]
            kind -->|dump| dumpDec{Update or delete shard?}
            kind -->|SRU| sruDec{Update or delete record?}
            sruDec -->|update| sruOpen[Hash record, compare with key store,<br/>find its shard, rebuild only dirty shards]
            keystore[(Record key store:<br/>record ID to shard + record hash)] -.-> sruOpen
            dumpDec -->|update| hash[Compute SHA-256 of each shard]
            sruOpen --> hash
            dumpDec -->|delete| del[Delete resource]
            sruDec -->|delete| sruDel[Remove record from key store,<br/>mark its shard dirty] --> hash

            hash --> check{New hash vs<br/>stored hash in manifest}
            manifest[(Manifest:<br/>shard to SHA-256 from Fedora)] -.-> check
            check -->|no entry: new shard| put[PUT with Digest header]
            check -->|hashes differ: content changed| put
            check -.->|hashes equal: unchanged,<br/>even if source date changed| skip([Skip, no upload])

            verify{Digest read back from Fedora<br/>equals local hash?}
            verify -->|yes: update manifest| manifest
            del -->|remove from manifest| manifest
        end

        subgraph S3[3. Transformation]
            when{Start transformation now?}
            when -->|now| transform[MARCXML]
            when -->|deferred| queue[Queue for next window] --> transform
            transform --> shacl{SHACL valid?}
            shacl -->|yes| send[Send transformed data<br/>PutSFTP]
        end

        subgraph S4[4. Indexing]
            sched([Indexing schedule]) --> newData{New transformed data?}
            newData -.->|no| noIdx([No indexing needed])
            newData -->|yes| idec{Index on the same night?}
            idec -->|now| idx[Nightly qlever index<br/>ssh]
            idec -->|later| wait[Wait for next night] --> idx
            idx --> onto[Insert HNA ontology<br/>SPARQL Update]
            onto --> rebuild[Rebuild index<br/>--restart-when-finished]
        end
    end

    subgraph FedoraSys[Fedora]
        fedora[(Fedora repository)]
    end

    subgraph QleverSys[Qlever server]
        qserver[(Qlever)]
        restart([Server restarted])
    end

    src -.->|poll| fetch
    src -.->|fetch dump| hash
    put -->|PUT| fedora
    del -->|DELETE| fedora
    fedora -.->|HEAD Want-Digest| verify
    put --> verify
    verify -->|no or Fedora error| fail
    verify -->|yes| when
    del --> when
    shacl -->|no| fail
    send -->|upload| qserver
    idx -.->|command| qserver
    onto -.->|HTTP API| qserver
    rebuild -.->|HTTP API| qserver
    qserver -.-> restart
```
