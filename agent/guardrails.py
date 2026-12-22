
import time
import re
from dataclasses import dataclass
from agent.config import (
    HIGH_VALUE_ORDER_THRESHOLD,
    CONFIRMATION_EXPIRY_SECONDS
)


def normalize_message(message):
    return re.sub(
        r"\s+", " ", message.strip().lower()
    ).rstrip(".!")


def is_explicit_confirmation(message):
    return normalize_message(message) in {
        "yes",
        "confirm",
        "confirm order",
        "yes please",
        "yes place the order",
        "place the order",
        "place order",
        "confirm my order",
        "yes confirm",
        "go ahead",
        "order now"
    }


def is_rejection(message):
    return normalize_message(message) in {
        "no",
        "no thanks",
        "don't order",
        "do not order",
        "cancel",
        "cancel confirmation",
        "not now",
        "stop"
    }


@dataclass
class ConfirmationGuard:

    confirmation_id: str = ""
    total: float = 0.0
    expires_at: float = 0.0
    confirmed: bool = False
    extra_confirmed: bool = False

    def register_preview(self, preview):

        self.reset()

        if not preview.get("confirmation_id"):
            raise ValueError("Invalid order preview")

        self.confirmation_id = preview["confirmation_id"]
        self.total = float(preview["total"])

        expiry = min(
            CONFIRMATION_EXPIRY_SECONDS,
            int(preview.get(
                "expires_in_seconds",
                CONFIRMATION_EXPIRY_SECONDS
            ))
        )

        self.expires_at = time.time() + expiry

    def is_active(self):

        return bool(
            self.confirmation_id
            and time.time() < self.expires_at
        )

    def requires_extra_confirmation(self):

        return self.total > HIGH_VALUE_ORDER_THRESHOLD

    def process_message(self, message):

        if not self.is_active():
            self.reset()
            return "NO_ACTIVE_PREVIEW"

        if is_rejection(message):
            self.reset()
            return "REJECTED"

        if not is_explicit_confirmation(message):
            return "WAITING_FOR_CONFIRMATION"

        if not self.confirmed:

            self.confirmed = True

            if self.requires_extra_confirmation():
                return "EXTRA_CONFIRMATION_REQUIRED"

            return "CONFIRMED"

        if self.requires_extra_confirmation():

            self.extra_confirmed = True

        return "CONFIRMED"

    def can_place_order(self):

        if not self.is_active():
            return False

        if not self.confirmed:
            return False

        if self.requires_extra_confirmation():
            return self.extra_confirmed

        return True

    def get_order_arguments(self):

        if not self.can_place_order():
            raise PermissionError(
                "Explicit customer confirmation required"
            )

        return {
            "confirmation_id": self.confirmation_id,
            "confirmed": True,
            "extra_confirmed": self.extra_confirmed
        }

    def reset(self):

        self.confirmation_id = ""
        self.total = 0.0
        self.expires_at = 0.0
        self.confirmed = False
        self.extra_confirmed = False
