"""흉내 낸 계정: accounts.py 처럼 부르고, team_sync 는 팀장 한 사람의 자료를 메모리에 둠"""


class AccountError(ValueError):
    pass


class OfflineError(AccountError):
    pass


class Account:
    AccountError, OfflineError = AccountError, OfflineError

    def __init__(self, dept="I", team=0, name="한팀장"):
        self.id, self.items, self.off, self.rev = "u-1", {}, False, 0
        self.head = {"id": self.id, "name": name, "dept": dept, "team": team, "lead": team == 0, "co": True}

    def uid(self):
        return self.id

    def me(self):
        return {"id": "han", "name": self.head["name"], "company": "예시안전", "email": "", "plan": "pro", "plan_text": "프로"}

    def rpc(self, fn, args):
        assert fn == "team_sync"
        if self.off:
            raise OfflineError("연결할 수 없습니다.")
        ok = {}
        for x in args["p_items"]:
            self.rev += 1
            if x["deleted"]:
                self.items.pop(x["id"], None)
            else:
                self.items[x["id"]] = {"id": x["id"], "kind": x["kind"], "dept": self.head["dept"], "team": x["team"], "job": x["job"], "data": x["data"], "at": x["at"], "rev": self.rev}
            ok[x["id"]] = self.rev
        return {"me": self.head, "org": "예시안전", "people": [dict(self.head)] + [{"id": "u-2", "name": "김가온", "team": 1, "lead": False}, {"id": "u-3", "name": "박다솔", "team": 2, "lead": False}], "tag": str(self.rev), "ok": ok, "bad": {}, "items": list(self.items.values())}
