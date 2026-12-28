Answer a question about a business database with one SQL query.

The database is the SQLite file /workspace/db/@DB@.sqlite. You can only read it. Use the `sqlite3` command in your shell to look at the tables and to try your query.

Question: @QUESTION@
@EVIDENCE@
1. Look at the tables that you need.
2. Write a query that answers the question. It must return exactly the columns that the question asks for, in the same order, and nothing more.
3. Run the query and check the result.
4. Write the query to /workspace/out/answer.sql. The file must contain only the SQL query.
5. Reply with the single word DONE.

Work alone. Do not search the web, do not start sub-agents, and do not ask questions.
