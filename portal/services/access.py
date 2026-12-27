"""
Giving people access to the orders of their company.

The office makes a personal link for a customer and sends it. Whoever opens it first gets access
with their own account, and after that the link is used up.
"""

from __future__ import annotations

from django.contrib.auth.models import User
from django.core.signing import BadSignature, Signer
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from main.models import Customer

from ..models import INVITATION_LASTS, CustomerAccess

SIGNER = Signer(salt="portal.invitation")


class InvitationNotValid(Exception):
    """The link is mistyped, used, withdrawn or too old."""


def get_access(customer: Customer) -> QuerySet[CustomerAccess]:
    """The accounts and invitations of a customer, newest first."""
    return customer.access.select_related("user", "invited_by").order_by("-invited_at", "-pk")


def get_customers_with_account() -> set[str]:
    """The ids of the customers who order for themselves."""
    return set(CustomerAccess.objects.exclude(user=None).values_list("customer_id", flat=True))


def invite(customer: Customer, invited_by: User) -> CustomerAccess:
    """Make an invitation for someone at this customer."""
    return CustomerAccess.objects.create(customer=customer, invited_by=invited_by)


def get_token(invitation: CustomerAccess) -> str:
    """The secret in the link of an invitation. It is the same every time."""
    return SIGNER.sign(invitation.pk)


def get_invitation(token: str) -> CustomerAccess:
    """The invitation behind a link that still works."""
    return _find_open_invitation(CustomerAccess.objects.select_related("customer"), token)


@transaction.atomic
def join(token: str, user: User) -> CustomerAccess:
    """Use a link to give this account access."""
    # When two people open the same link, the second one waits here and then finds it used
    access = _find_open_invitation(CustomerAccess.objects.select_for_update(), token)
    access.user = user
    access.save(update_fields=["user"])
    return access


def _find_open_invitation(rows: QuerySet[CustomerAccess], token: str) -> CustomerAccess:
    oldest = timezone.now() - INVITATION_LASTS
    try:
        return rows.get(pk=SIGNER.unsign(token), user=None, invited_at__gt=oldest)
    except (BadSignature, CustomerAccess.DoesNotExist):
        raise InvitationNotValid from None

