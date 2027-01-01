# spark-local-lineage

Use **AWS Glue Data Quality** and **AWS Glue Data Lineage** from Spark running on your own machine, writing Iceberg tables to Amazon S3 Tables. No EMR cluster, Glue job or event conversion script.

```
customers + orders -> data quality checks -> customer_orders_summary -> data quality checks
        \____________________ lineage sent to the Glue Data Catalog ____________________/
```

## What is here

| File | What it does |
|---|---|
| `run.sh` + `job.py` | Lineage **and** data quality: creates two tables, checks them, builds an aggregate, checks it |
| `run_spark_sql_local.sh` + `create_tables_spark.sql` | Lineage only, in plain Spark SQL |
| `download_jars.py` | Downloads the JARs into `jars/` |
| `clean_up.sh` | Deletes the tables and namespaces |

## How it works

| JAR | Purpose | Source |
|---|---|---|
| `GlueOpenLineageSpark-1.0.jar` | Lineage: AWS build of OpenLineage with the `amazon_glue_api` transport | AWS's public EMR on EKS image |
| `dq-core-2.1.0.jar` | Data quality: `software.amazon.dataquality.EvaluateDataQuality` | Same image |
| `bundle-2.55.8.jar` | AWS SDK for Java v2, used by both | Maven Central |

The first two are not on Maven Central. `download_jars.py` reads them out of the `emr-spark-8.2.0` image on ECR Public, without Docker.

- **Lineage:** Spark's OpenLineage listener posts events to Glue as tables are written.
- **Data quality:** `job.py` calls the class in `dq-core` directly, so the `awsdataquality` Python package is not needed. The library refuses to start on a plain laptop, so `run.sh` sets `spark.emr.clusterId` and `spark.emr.stepId` to present your machine as EMR on EC2.

## Requirements

- Spark 4.0 (Scala 2.13) with Java 17. Tested with Spark 4.0.1 on macOS.
- Python 3.8+ and the AWS CLI
- An S3 table bucket
- AWS credentials with access to the table bucket, plus:
  - `glue:PostLineageEvent`
  - `glue:PublishDataQuality`, `glue:AccessDataQualityRuntimeConfiguration`, `glue:GetTable`, `glue:GetDatabase`

## Get the JARs

Use either option. Both put the three files in a `jars/` folder next to `run.sh`.

**Option 1: script** (checks each file's checksum)

```bash
python3 download_jars.py
```

**Option 2: Google Drive**

Download all three files from [this Google Drive folder](https://drive.google.com/drive/folders/17wXADMJvEUZfKf5TdRAqMw1_tpZ8shB8?usp=sharing) into `jars/`. To check them, run `shasum -a 256 jars/*.jar` and compare:

```
2e14bc01dc2c5ab0f476aecb911c13830229ca63144e99083760636aeec68aff  GlueOpenLineageSpark-1.0.jar
48be6d815ec9973cb20b3112b84fceeb5e3902a231f9175c33646c2936bc9557  bundle-2.55.8.jar
9e12ee09567e2a8c8a9381fe94691c0950448627ca9c30c133210c527e2e5923  dq-core-2.1.0.jar
```

## Run it

```bash
export AWS_PROFILE=<your-profile>
export TABLE_BUCKET_ARN=arn:aws:s3tables:<region>:<account-id>:bucket/<table-bucket>

./run.sh                    # all checks pass
BAD_ROW=1 ./run.sh          # adds a bad order
```

With the bad row, the checks on `orders` fail and the aggregate is not rebuilt:

```
=== Data quality: orders ===
  Passed  RowCount > 0
  Failed  IsComplete "order_id"  Value: 0.8 does not meet the constraint requirement!
  Passed  IsUnique "order_id"
  Failed  ColumnValues "amount" > 0  Value: -5.0 does not meet the constraint requirement!

FAILED: input checks did not pass; aggregate not rebuilt.
```

The rules are written in [DQDL](https://docs.aws.amazon.com/glue/latest/dg/dqdl.html) inside `job.py`; edit them there.

### See the results

- **Lineage:** after a minute or so, open `customer_orders_summary` in the AWS Glue console and choose the **Lineage** tab.
- **Data quality:** results are published to Glue Data Quality:

```bash
aws glue list-data-quality-results --region <region> --max-results 10
```

### Lineage only, with Spark SQL

```bash
./run_spark_sql_local.sh -f create_tables_spark.sql
```

This creates its tables in the `test` namespace. Each run inserts the sample rows again.

### Clean up

```bash
./clean_up.sh               # the namespace run.sh creates
./clean_up.sh test          # the namespace the SQL script creates
```

It lists the tables and asks before deleting. Published lineage and data quality results are not removed.

## Notes

- AWS only documents these libraries for EMR and Glue. Using them with local Spark, including presenting your machine as EMR, is unsupported and may break.
- Published data quality results are recorded as coming from the made-up cluster `j-LOCALDQTEST`.
- The JARs are not included in this repo. We found no license file in the lineage or data quality JARs, so check AWS's terms before redistributing them.
- Some OpenLineage warnings in the Spark output are expected.

## References

- [Lineage for Amazon EMR](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-emr.html)
- [Lineage for AWS Glue ETL jobs](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-glue-etl.html)
- [Amazon EMR Data Quality](https://docs.aws.amazon.com/emr/latest/ManagementGuide/emr-data-quality.html)
