from enum import Enum
from typing import Dict, Set


class ConversationState(str, Enum):
    INITIATED = "INITIATED"
    CONTACTING = "CONTACTING"
    AWAITING_CUSTOMER = "AWAITING_CUSTOMER"
    COLLECTING_SLOT = "COLLECTING_SLOT"
    COLLECTING_ADDRESS = "COLLECTING_ADDRESS"
    COLLECTING_LANDMARK = "COLLECTING_LANDMARK"
    VALIDATING_PINCODE = "VALIDATING_PINCODE"
    CONFIRMING_PREPAID = "CONFIRMING_PREPAID"
    AWAITING_FINAL_CONFIRMATION = "AWAITING_FINAL_CONFIRMATION"
    ACTION_PENDING = "ACTION_PENDING"
    RESOLVED = "RESOLVED"
    RTO_CONFIRMED = "RTO_CONFIRMED"
    HUMAN_HANDOFF = "HUMAN_HANDOFF"
    OPTED_OUT = "OPTED_OUT"
    CLOSED = "CLOSED"


TERMINAL_STATES: Set[ConversationState] = {
    ConversationState.RESOLVED,
    ConversationState.RTO_CONFIRMED,
    ConversationState.OPTED_OUT,
    ConversationState.CLOSED,
}

# Explicit allow-list of legal state transitions enforced by the backend.
ALLOWED_TRANSITIONS: Dict[ConversationState, Set[ConversationState]] = {
    ConversationState.INITIATED: {
        ConversationState.CONTACTING,
        ConversationState.AWAITING_CUSTOMER,
        ConversationState.OPTED_OUT,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.CLOSED,
    },
    ConversationState.CONTACTING: {
        ConversationState.AWAITING_CUSTOMER,
        ConversationState.COLLECTING_SLOT,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.CONFIRMING_PREPAID,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.AWAITING_CUSTOMER: {
        ConversationState.AWAITING_CUSTOMER,
        ConversationState.COLLECTING_SLOT,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.COLLECTING_LANDMARK,
        ConversationState.VALIDATING_PINCODE,
        ConversationState.CONFIRMING_PREPAID,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.COLLECTING_SLOT: {
        ConversationState.COLLECTING_SLOT,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.CONFIRMING_PREPAID,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.COLLECTING_ADDRESS: {
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.COLLECTING_LANDMARK,
        ConversationState.VALIDATING_PINCODE,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.COLLECTING_LANDMARK: {
        ConversationState.COLLECTING_LANDMARK,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.VALIDATING_PINCODE,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.VALIDATING_PINCODE: {
        ConversationState.VALIDATING_PINCODE,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.COLLECTING_LANDMARK,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.CONFIRMING_PREPAID: {
        ConversationState.CONFIRMING_PREPAID,
        ConversationState.COLLECTING_SLOT,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.ACTION_PENDING,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.AWAITING_FINAL_CONFIRMATION: {
        ConversationState.AWAITING_FINAL_CONFIRMATION,
        ConversationState.ACTION_PENDING,
        ConversationState.COLLECTING_SLOT,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.COLLECTING_LANDMARK,
        ConversationState.VALIDATING_PINCODE,
        ConversationState.CONFIRMING_PREPAID,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.ACTION_PENDING: {
        ConversationState.RESOLVED,
        ConversationState.RTO_CONFIRMED,
        ConversationState.OPTED_OUT,
        ConversationState.HUMAN_HANDOFF,
        ConversationState.AWAITING_FINAL_CONFIRMATION,
    },
    ConversationState.RESOLVED: {
        ConversationState.CLOSED,
        ConversationState.OPTED_OUT,
        ConversationState.HUMAN_HANDOFF,
    },
    ConversationState.RTO_CONFIRMED: {
        ConversationState.CLOSED,
        ConversationState.OPTED_OUT,
        ConversationState.HUMAN_HANDOFF,
    },
    ConversationState.HUMAN_HANDOFF: {
        ConversationState.AWAITING_CUSTOMER,
        ConversationState.COLLECTING_SLOT,
        ConversationState.COLLECTING_ADDRESS,
        ConversationState.CONFIRMING_PREPAID,
        ConversationState.RESOLVED,
        ConversationState.RTO_CONFIRMED,
        ConversationState.OPTED_OUT,
        ConversationState.CLOSED,
    },
    ConversationState.OPTED_OUT: set(),
    ConversationState.CLOSED: set(),
}


class InvalidStateTransition(Exception):
    def __init__(self, current: ConversationState, target: ConversationState):
        self.current = current
        self.target = target
        super().__init__(f"Disallowed conversation transition: {current.value} -> {target.value}")


def transition_state(current: str | ConversationState, target: ConversationState) -> ConversationState:
    cur = current if isinstance(current, ConversationState) else ConversationState(current)
    if target == cur and cur not in TERMINAL_STATES:
        return target
    if target not in ALLOWED_TRANSITIONS.get(cur, set()):
        raise InvalidStateTransition(cur, target)
    return target
