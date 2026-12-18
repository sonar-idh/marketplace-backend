# QLever Data Ingestion Workflow 

This routine describes the workflow of creating a new QLever index for SoNAR. 

## Donwload GND Data

```bash
cd input_data
curl --output-dir ./gnd_data --create-dirs --remote-name-all -fL https://data.dnb.de/opendata/authorities-gnd-koerperschaft_lds.ttl.gz https://data.dnb.de/opendata/authorities-gnd-person_lds.ttl.gz https://data.dnb.de/opendata/authorities-gnd-sachbegriff_lds.ttl.gz
# This step will probably not be necessary in the future as GND dumps will be archived with Fedora 
```

## Remove existing export index files and start export index build

```bash
cd export_index
find . -mindepth 1 -maxdepth 1  ! -name Qleverfile ! -name Qleverfile-ui.yml -exec rm -rf {} +
export QLEVER_ACCESS_TOKEN='<TOKEN>'
qlever index # currently running instances of qlever-server should be stopped before
```

## Insert relation quads via script 

```bash
qlever start
bash ../sparql_queries/insert_statements.sh  
```

## Export inserted relations and move to export_data folder

```bash
bash ../sparql_queries/export_statements.sh
```

## Manual check, whether exports ran without errors:

```bash
grep -c "An error has occurred" input_data/export_data/corr.nq  # hast to be 0
grep -vE '^<[^>]*> <[^>]*> (<|")' input_data/export_data/corr.nq | head # Check if format is correct
```
 
## Build full index from all triples and quads

```bash
cd ../export_index
qlever stop
cd ../full_index
qlever index
```

