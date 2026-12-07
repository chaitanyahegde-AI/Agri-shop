# Migrations
For this prototype the schema is managed by `database/schema.sql` (and `db.create_all()` adds any missing table at start-up).
If you change a model later, regenerate the SQL with `python database/export_sql.py`,
or add Flask-Migrate (Alembic) and keep migration scripts in this folder.
