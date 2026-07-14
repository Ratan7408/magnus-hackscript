#!/usr/bin/env python3
"""
Create or reset a MagnusBilling ADMIN panel login on a remote/local server.

Magnus admin passwords are stored as SHA1(password) in pkg_user.
Administrator group is typically id_group = 1.

Examples:
  # Create new admin on this server
  python3 create_magnus_admin.py --ip 127.0.0.1 --user myadmin --password 'Secret123!'

  # Create/reset on a remote Magnus MySQL host
  python3 create_magnus_admin.py --ip 103.252.119.18 \\
      --db-user mbillingUser --db-pass 'YOUR_DB_PASS' \\
      --user skyadmin --password 'ChangeMe!'

  # Only reset password if user already exists
  python3 create_magnus_admin.py --ip 127.0.0.1 --user root --password magnus --reset-only
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import datetime

try:
    import mysql.connector
except ImportError:
    print("Missing dependency. Install with:\n  pip3 install mysql-connector-python")
    sys.exit(1)


def sha1_password(plain: str) -> str:
    return hashlib.sha1(plain.encode("utf-8")).hexdigest()


def connect(args):
    return mysql.connector.connect(
        host=args.ip,
        port=args.db_port,
        user=args.db_user,
        password=args.db_pass,
        database=args.db_name,
        connection_timeout=10,
    )


def find_user(cur, username: str):
    cur.execute(
        "SELECT id, username, id_group, active FROM pkg_user WHERE username = %s LIMIT 1",
        (username,),
    )
    return cur.fetchone()


def create_admin(cur, username: str, password_sha1: str, email: str):
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute(
        """
        INSERT INTO pkg_user (
            id_user, id_group, id_plan, username, password, credit, active,
            creationdate, firstname, lastname, email, language, typepaid
        ) VALUES (
            NULL, 1, NULL, %s, %s, 0, 1,
            %s, %s, 'Admin', %s, 'en', 0
        )
        """,
        (username, password_sha1, now, username, email),
    )
    return cur.lastrowid


def update_admin(cur, user_id: int, password_sha1: str, force_admin_group: bool):
    if force_admin_group:
        cur.execute(
            "UPDATE pkg_user SET password = %s, id_group = 1, active = 1 WHERE id = %s",
            (password_sha1, user_id),
        )
    else:
        cur.execute(
            "UPDATE pkg_user SET password = %s, active = 1 WHERE id = %s",
            (password_sha1, user_id),
        )


def main():
    p = argparse.ArgumentParser(
        description="Create MagnusBilling admin login using Magnus MySQL server IP"
    )
    p.add_argument("--ip", required=True, help="Magnus / MySQL server IP (e.g. 127.0.0.1)")
    p.add_argument("--db-port", type=int, default=3306, help="MySQL port (default 3306)")
    p.add_argument("--db-name", default="mbilling", help="Database name (default mbilling)")
    p.add_argument("--db-user", default="mbillingUser", help="MySQL username")
    p.add_argument("--db-pass", required=True, help="MySQL password")
    p.add_argument("--user", required=True, help="Magnus admin panel username to create/reset")
    p.add_argument("--password", required=True, help="Plain password for Magnus admin login")
    p.add_argument(
        "--email",
        default="",
        help="Email for new admin (default: <user>@local)",
    )
    p.add_argument(
        "--reset-only",
        action="store_true",
        help="Do not create — only reset password if username already exists",
    )
    p.add_argument(
        "--keep-group",
        action="store_true",
        help="When resetting, do not force id_group=1 (Administrator)",
    )
    args = p.parse_args()

    if len(args.password) < 4:
        print("ERROR: password must be at least 4 characters")
        sys.exit(1)

    email = args.email or f"{args.user}@local"
    password_sha1 = sha1_password(args.password)

    print(f"Connecting to MySQL at {args.ip}:{args.db_port}/{args.db_name} ...")
    try:
        conn = connect(args)
    except Exception as e:
        print(f"ERROR: cannot connect — {e}")
        print("Tips: allow MySQL from this IP, check --db-user/--db-pass, open port 3306.")
        sys.exit(1)

    cur = conn.cursor(dictionary=True)
    try:
        existing = find_user(cur, args.user)

        if existing:
            update_admin(
                cur,
                existing["id"],
                password_sha1,
                force_admin_group=not args.keep_group,
            )
            conn.commit()
            action = "UPDATED"
            user_id = existing["id"]
        else:
            if args.reset_only:
                print(f"ERROR: user '{args.user}' not found (and --reset-only was set)")
                sys.exit(1)
            user_id = create_admin(cur, args.user, password_sha1, email)
            conn.commit()
            action = "CREATED"

        cur.execute(
            "SELECT id, username, id_group, active FROM pkg_user WHERE id = %s",
            (user_id,),
        )
        row = cur.fetchone()

        print()
        print(f"✅ {action} Magnus admin login")
        print(f"   User ID   : {row['id']}")
        print(f"   Username  : {row['username']}")
        print(f"   Password  : {args.password}")
        print(f"   id_group  : {row['id_group']}  (1 = Administrator)")
        print(f"   Active    : {row['active']}")
        print()
        print("Login URL:")
        print(f"   http://{args.ip}/mbilling")
        print(f"   https://{args.ip}/mbilling")
        print()
        print("Open that URL and sign in with the username/password above.")
    except Exception as e:
        conn.rollback()
        print(f"ERROR: {e}")
        sys.exit(1)
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
