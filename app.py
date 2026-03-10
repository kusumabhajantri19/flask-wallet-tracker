from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from models.user import db, User, Transaction
from datetime import datetime
from werkzeug.security import check_password_hash   # ADDED

app = Flask(__name__)
app.secret_key = "secret123"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///wallet.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

BANKS = ["HDFC Bank", "ICICI Bank", "SBI", "Axis Bank", "Kotak Mahindra"]

with app.app_context():
    db.create_all()

    if not User.query.first():

        u1 = User(username="khushi", balance=1000)
        u1.set_pin("4444")

        u2 = User(username="ananya", balance=500)
        u2.set_pin("1111")

        u3 = User(username="rohit", balance=300)
        u3.set_pin("4321")

        u4 = User(username="sneha", balance=400)
        u4.set_pin("2222")

        u5 = User(username="ravina", balance=600)
        u5.set_pin("3333")

        db.session.add_all([u1, u2, u3, u4, u5])
        db.session.commit()

# ---------------- LOGIN ----------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        pin = request.form["pin"]
        user = User.query.filter_by(username=username).first()

        # CHANGED PIN CHECK
        if user and check_password_hash(user.pin_hash, pin):
            session["user"] = user.username
            session["user_id"] = user.id
            return redirect("/dashboard")

        return render_template("login.html", error="Invalid login")
    return render_template("login.html")

# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/")

    user = User.query.filter_by(username=session["user"]).first()

    recent_tx = Transaction.query.filter(
    Transaction.sender_id == user.id
).order_by(Transaction.timestamp.desc()).limit(1).all()

    now = datetime.now()
    latest_pending_found = False

    for t in recent_tx:
        t.receiver_name = User.query.get(t.receiver_id).username if t.receiver_id else "Bank"

        if t.status == "pending" and not latest_pending_found:
            elapsed = (now - t.timestamp).total_seconds()
            if elapsed > 5:
                t.status = "completed"
                t.can_undo = False
            else:
                t.can_undo = True
                latest_pending_found = True
            db.session.commit()
        else:
            if t.status == "pending":
                t.status = "completed"
                t.can_undo = False
                db.session.commit()
            else:
                t.can_undo = False

    return render_template("dashboard.html", user=user.username, balance=user.balance, recent=recent_tx if recent_tx else None)

# ---------------- TO MOBILE ----------------
@app.route("/mobile")
def mobile():
    if "user" not in session:
        return redirect("/")

    current_user = User.query.filter_by(username=session["user"]).first()
    mobiles = [u.username for u in User.query.filter(User.username != current_user.username).all()]
    return render_template("mobile.html", mobiles=mobiles, balance=current_user.balance)

# ---------------- TO BANK ----------------
@app.route("/bank")
def bank():
    if "user" not in session:
        return redirect("/")

    current_user = User.query.filter_by(username=session["user"]).first()
    return render_template("bank.html", banks=BANKS, balance=current_user.balance)

# ---------------- SEND FORM ----------------
@app.route("/send/<name>")
def send_form(name):
    if "user" not in session:
        return redirect("/")

    current_user = User.query.filter_by(username=session["user"]).first()
    receiver = User.query.filter_by(username=name).first()
    receiver_name = receiver.username if receiver else name

    return render_template("send_form.html", recipient=receiver_name, current_balance=current_user.balance)

# ---------------- SEND MONEY ----------------
@app.route("/send", methods=["POST"])
def send():
    if "user" not in session:
        return redirect("/")

    sender = User.query.filter_by(username=session["user"]).first()
    receiver = User.query.filter_by(username=request.form["to"]).first()
    pin = request.form["pin"]

    try:
        amount = float(request.form["amount"])
    except:
        return dashboard()

    # CHANGED PIN CHECK
    if not sender or not check_password_hash(sender.pin_hash, pin) or sender.balance < amount:
        return redirect("/dashboard")

    sender_before = sender.balance
    sender.balance -= amount
    db.session.commit()

    if receiver:
        receiver_before = receiver.balance
        receiver.balance += amount
        db.session.commit()
    else:
        receiver_before = None

    tx = Transaction(
        sender_id=sender.id,
        receiver_id=receiver.id if receiver else None,
        amount=amount,
        balance_before=sender_before,
        balance_after=sender.balance,
        receiver_balance_before=receiver_before,
        receiver_balance_after=receiver.balance if receiver else None,
        timestamp=datetime.now(),
        status="pending"
    )
    db.session.add(tx)
    db.session.commit()

    return redirect("/dashboard")

# ---------------- UNDO PAYMENT ----------------
@app.route("/undo/<int:tx_id>", methods=["POST"])
def undo(tx_id):
    if "user" not in session:
        return redirect("/")

    tx = Transaction.query.get(tx_id)
    if not tx or tx.status != "pending":
        return redirect("/dashboard")

    sender = User.query.get(tx.sender_id)
    receiver = User.query.get(tx.receiver_id) if tx.receiver_id else None

    sender.balance = tx.balance_before
    if receiver:
        receiver.balance = tx.receiver_balance_before

    tx.status = "undone"
    db.session.commit()

    return redirect("/dashboard")

# ---------------- RECEIVE ----------------
@app.route("/receive")
def receive():
    if "user" not in session:
        return redirect("/")

    user = User.query.filter_by(username=session["user"]).first()
    received_tx = Transaction.query.filter(
        (Transaction.receiver_id == user.id) & (Transaction.status != "canceled")
    ).order_by(Transaction.timestamp.desc()).all()

    total_received = 0
    for t in received_tx:
        sender = User.query.get(t.sender_id)
        t.sender_name = sender.username if sender else "Unknown"
        t.balance_before = t.receiver_balance_before
        t.balance_after = t.receiver_balance_after
        total_received += t.amount

    return render_template("receive.html", user=user.username, received_tx=received_tx, total_received=total_received, balance=user.balance)

# ---------------- PERSON HISTORY ----------------
@app.route("/person-history")
@app.route("/person-history/<name>")
def person_history(name=None):
    if "user" not in session:
        return redirect("/")

    user = User.query.filter_by(username=session["user"]).first()
    sent_tx = Transaction.query.filter(
        (Transaction.sender_id == user.id) & (Transaction.status != "undone")
    ).order_by(Transaction.timestamp.desc()).all()

    if not name:
        people = {}
        for t in sent_tx:
            receiver = User.query.get(t.receiver_id) if t.receiver_id else None
            rname = receiver.username if receiver else "Bank"
            people[rname] = True
        return render_template("person_history.html", persons=people)
    else:
        transactions = []
        for t in sent_tx:
            receiver_name = User.query.get(t.receiver_id).username if t.receiver_id else "Bank"
            if receiver_name != name:
                continue
            transactions.append({
                "sender_name": user.username,
                "receiver_name": receiver_name,
                "amount": t.amount,
                "balance_before": t.balance_before,
                "balance_after": t.balance_after,
                "timestamp": t.timestamp
            })
        total_sent = sum([t["amount"] for t in transactions])
        return render_template("person_history.html", persons=None, transactions=transactions, name=name, total_sent=total_sent, current_balance=user.balance)

# ---------------- SCAN ----------------
@app.route("/scan")
def scan():
    if "user" not in session:
        return redirect("/")

    current_user = User.query.filter_by(username=session["user"]).first()
    receivers = [u.username for u in User.query.filter(User.username != current_user.username).all()]

    return render_template("scan.html", user=current_user.username, balance=current_user.balance, receivers=receivers)

# ---------------- BALANCE ----------------
@app.route("/balance")
def balance_page():
    if "user" not in session:
        return redirect("/")

    user = User.query.filter_by(username=session["user"]).first()
    return render_template("balance.html", user=user.username, balance=user.balance)

# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)