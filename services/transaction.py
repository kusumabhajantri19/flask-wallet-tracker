
import json
import os
from datetime import datetime
from models.user import User

FILE = "data/transactions.json"

class Transaction:

    @staticmethod
    def load():
        if not os.path.exists(FILE):
            return []
        return json.load(open(FILE))

    @staticmethod
    def save(txns):
        json.dump(txns, open(FILE, "w"), indent=2)

    @staticmethod
    def send(sender, receiver, amount):
        if User.balance(sender) < amount:
            return False

        User.update_balance(sender, -amount)
        User.update_balance(receiver, amount)

        txns = Transaction.load()
        txns.append({
            "from": sender,
            "to": receiver,
            "amount": amount,
            "time": datetime.now().strftime("%d %b %Y %I:%M %p")
        })
        Transaction.save(txns)
        return True

    @staticmethod
    def recent(username, limit=5):
        txns = [t for t in Transaction.load()
                if t["from"] == username or t["to"] == username]
        return txns[::-1][:limit]

    @staticmethod
    def summary(username):
        sent = received = 0
        per_person = {}

        for t in Transaction.load():
            if t["from"] == username:
                sent += t["amount"]
                per_person[t["to"]] = per_person.get(t["to"], 0) + t["amount"]
            if t["to"] == username:
                received += t["amount"]

        return sent, received, per_person
