from datetime import datetime, timezone
from extensions import db


class Subscription(db.Model):
    __tablename__ = "subscriptions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    billing_cycle = db.Column(db.String(10), nullable=False)   # weekly, monthly, quarterly, yearly
    next_payment_date = db.Column(db.Date, nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(10), nullable=False, default="active")   # active, paused, cancelled
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (db.CheckConstraint("amount > 0", name="ck_sub_amount_positive"),)

    user = db.relationship("User", backref=db.backref("subscriptions", cascade="all, delete-orphan", lazy=True))
    category = db.relationship("Category")