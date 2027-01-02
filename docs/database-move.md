# Moving the database

`tools/copy_database.py` copies the live rows from Supabase, accounts included, and compares counts
and checksums. It only reads Supabase. If any table does not match, cnr is left as it was. Run it
once to test, and again at the switch.

On the server, in the cnr folder:

1. `make up` and `make tables`.
2. In Supabase press Connect, and copy the **Session pooler** address (port 5432). Then:

       read -rs SOURCE_DATABASE_URL && export SOURCE_DATABASE_URL

   Paste it and press Enter. It is not shown and stays out of the shell history.
3. `make copy-database ARGS=--check` compares and changes nothing. Before the first copy every table
   says DIFFERENT.
4. `make copy-database`. Add `ARGS=--no-demo` to leave out the made-up surveillance records.
5. Put `ncp-terms.csv` and `ncp-terms-other.csv` in the cnr folder, then `make ncp-terms` to check it and
   `make ncp-terms ARGS=--load`. `tools/load_ncp_terms.py` says what they hold.
6. `make backup restore-test`, then `unset SOURCE_DATABASE_URL`.

If cnr already has keys, records or documents of its own, the copy stops and says so.
`ARGS=--replace` deletes them. Rows in `clinical_reference_values` that are only in cnr always stay.

Not copied: the NCP diagnosis terms. The source has the 2006 edition and cnr uses only 2020, where the
same code can mean another thing (NI-5.2 was malnutrition). Until step 5 is done, `$diagnose` answers
503 for NCP codes and the care plan marks its codes as not checked. Also not copied: FatSecret foods (its terms allow a day at most), old health checks and request logs,
and the upload job list. What NutriMind remembered of its visitors' questions is copied but no longer
found, because the website has no key of its own here. It starts again with the next question.

At the switch: stop changes on the old API, run step 4 again, then move the traffic.
Once cnr is live, never run the copy again: it would overwrite newer rows.
