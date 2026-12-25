# spark-local-lineage

Run Spark SQL on your laptop against Amazon S3 Tables and have lineage show up automatically in the AWS Glue Data Catalog. No EMR cluster, Glue job or event conversion script.

```
customers + orders -> local Spark job -> customer_orders_summary
```

## How it works

Glue 6.1+ and EMR `emr-spark-8.2.0`+ capture lineage with an AWS build of OpenLineage that adds an `amazon_glue_api` transport. That JAR is not on Maven Central, but it is inside AWS's public EMR on EKS image. `download_jars.py` reads it from there, and `run_spark_sql_local.sh` adds it to local Spark.

## Requirements

- Spark 4.0 (Scala 2.13) with Java 17. Tested with Spark 4.0.1 on macOS.
- Python 3 and the AWS CLI
- An S3 table bucket
- AWS credentials with access to the table bucket and `glue:PostLineageEvent`

## Run it

```bash
python3 download_jars.py    # about 760 MB saved to jars/

export AWS_PROFILE=<your-profile>
export TABLE_BUCKET_ARN=arn:aws:s3tables:<region>:<account-id>:bucket/<table-bucket>

./run_spark_sql_local.sh -f create_tables_spark.sql
```

After a minute or so, open `customer_orders_summary` in the AWS Glue console and choose the **Lineage** tab.

The SQL creates its tables in the `test` namespace. Each run inserts the sample rows again, so drop the tables first for a clean run.

## Notes

- AWS only documents this lineage library for EMR and Glue. Using it with local Spark is unsupported and may break.
- The JARs are not included in this repo. The lineage JAR has no license file, so check AWS's terms before redistributing it.
- Some OpenLineage warnings in the Spark output are expected.

## References

- [Lineage for Amazon EMR](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-emr.html)
- [Lineage for AWS Glue ETL jobs](https://docs.aws.amazon.com/glue/latest/dg/catalog-lineage-glue-etl.html)
