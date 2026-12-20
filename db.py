import secrets
from werkzeug.security import generate_password_hash

USERS = []
SUBMISSIONS = []
CLICKS = []

_NEXT_USER_ID = 1
_NEXT_SUB_ID = 1
_NEXT_CLICK_ID = 1


def _seed_demo_user():
    global _NEXT_USER_ID
    if USERS:
        return
    USERS.append({
        "id": _NEXT_USER_ID,
        "full_name": "Demo User",
        "phone": "0700000000",
        "password_hash": generate_password_hash("1234"),
        "referral_code": "BD" + secrets.token_hex(3).upper(),
        "referred_by": None,
        "tier": None,
        "pending_tier": None,
        "payment_ref": None,
        "is_activated": 0,
        "referral_credited": 0,
        "total_balance": 0.0,
        "referrals_since_payout": 0,
        "require_referral_gate": 0,
    })
    _NEXT_USER_ID += 1


_seed_demo_user()


class MemoryCursor:
    def __init__(self):
        self.lastrowid = None
        self._result = None
        self._results = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, query, params=None):
        global _NEXT_USER_ID, _NEXT_SUB_ID, _NEXT_CLICK_ID
        params = params or ()
        q = " ".join(query.split()).upper()
        self._result = None
        self._results = []

        if q.startswith("INSERT INTO LINK_CLICKS"):
            ref_code, ip = params
            CLICKS.append({
                "id": _NEXT_CLICK_ID,
                "referral_code": ref_code,
                "ip_address": ip,
            })
            _NEXT_CLICK_ID += 1

        elif q.startswith("INSERT INTO USERS"):
            full_name, phone, password_hash, ref_code, referred_by = params
            if any(u["phone"] == phone for u in USERS):
                raise ValueError("Duplicate phone")
            user = {
                "id": _NEXT_USER_ID,
                "full_name": full_name,
                "phone": phone,
                "password_hash": password_hash,
                "referral_code": ref_code,
                "referred_by": referred_by,
                "tier": None,
                "pending_tier": None,
                "payment_ref": None,
                "is_activated": 0,
                "referral_credited": 0,
                "total_balance": 0.0,
                "referrals_since_payout": 0,
                "require_referral_gate": 0,
            }
            USERS.append(user)
            self.lastrowid = _NEXT_USER_ID
            _NEXT_USER_ID += 1

        elif q.startswith("SELECT * FROM USERS WHERE PHONE ="):
            (phone,) = params
            self._result = next((u for u in USERS if u["phone"] == phone), None)

        elif q.startswith("SELECT * FROM USERS WHERE ID ="):
            (uid,) = params
            self._result = next((u for u in USERS if u["id"] == uid), None)

        elif q.startswith("SELECT * FROM USERS WHERE REFERRAL_CODE ="):
            (code,) = params
            code_norm = (code or "").strip().upper()
            self._result = next((u for u in USERS if (u["referral_code"] or "").upper() == code_norm), None)

        elif q.startswith("UPDATE USERS SET PENDING_TIER ="):
            pending_tier, payment_ref, uid = params
            for u in USERS:
                if u["id"] == uid:
                    u["pending_tier"] = pending_tier
                    u["payment_ref"] = payment_ref

        elif "UPDATE USERS SET TIER =" in q:
            tier, uid = params
            for u in USERS:
                if u["id"] == uid:
                    u["tier"] = tier
                    u["pending_tier"] = None
                    u["is_activated"] = 1

        elif "SET TOTAL_BALANCE = TOTAL_BALANCE +" in q and "REFERRALS_SINCE_PAYOUT" in q:
            bonus, ref_id = params
            for u in USERS:
                if u["id"] == ref_id:
                    u["total_balance"] += float(bonus)
                    u["referrals_since_payout"] += 1

        elif "SET TOTAL_BALANCE = TOTAL_BALANCE +" in q and "REQUIRE_REFERRAL_GATE" not in q:
            payout, uid = params
            for u in USERS:
                if u["id"] == uid:
                    u["total_balance"] += float(payout)

        elif q.startswith("UPDATE USERS SET REQUIRE_REFERRAL_GATE ="):
            flag, uid = params
            for u in USERS:
                if u["id"] == uid:
                    u["require_referral_gate"] = int(flag)

        elif q.startswith("UPDATE USERS SET TOTAL_BALANCE = 0"):
            (uid,) = params
            for u in USERS:
                if u["id"] == uid:
                    u["total_balance"] = 0.0
                    u["require_referral_gate"] = 0
                    u["referrals_since_payout"] = 0

        elif q.startswith("INSERT INTO SUBMISSIONS"):
            uid, views, path, payout = params
            SUBMISSIONS.append({
                "id": _NEXT_SUB_ID,
                "user_id": uid,
                "views_claimed": views,
                "screenshot_path": path,
                "estimated_payout": payout,
                "status": "pending_review",
            })
            _NEXT_SUB_ID += 1

    def fetchone(self):
        return dict(self._result) if self._result is not None else None

    def fetchall(self):
        return [dict(r) for r in self._results]


class MemoryConn:
    def cursor(self):
        return MemoryCursor()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def get_db():
    return MemoryConn()