
import os
import psycopg


def check_permissions():
    with psycopg.connect(
        host=os.getenv("DB_HOST", "db"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"]
    ) as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT current_user")
            user = cursor.fetchone()[0]

            assert user == "maritime_api"
            print(f"PASS: Connected as {user}")

            tables = [
                "ais_positions",
                "vessel_statistics",
                "data_quality"
            ]

            for table in tables:
                for privilege in [
                    "SELECT",
                    "INSERT",
                    "UPDATE",
                    "DELETE",
                    "TRUNCATE"
                ]:
                    cursor.execute(
                        """
                        SELECT has_table_privilege(
                            %s::text, %s::text
                        )
                        """,
                        (f"public.{table}", privilege)
                    )

                    allowed = cursor.fetchone()[0]
                    expected = privilege == "SELECT"

                    assert allowed == expected, (
                        f"Unexpected permission: "
                        f"{table} - {privilege}"
                    )

                print(f"PASS: {table} is read-only")

    print("\nALL DATABASE PERMISSION TESTS PASSED")


if __name__ == "__main__":
    check_permissions()
