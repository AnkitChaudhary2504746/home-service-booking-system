"""HTTP endpoints for customers. Admin only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.database import DbSession
from app.core.schemas import CONFLICT, NOT_FOUND, Page, Pagination, PathId
from app.modules.customers.models import Customer
from app.modules.customers.schemas import CustomerAdmin, CustomerCreate, CustomerUpdate
from app.modules.customers.service import CustomerService

admin_router = APIRouter(prefix="/admin/customers", tags=["Admin: Customers"])


def get_customer_service(db: DbSession) -> CustomerService:
    return CustomerService(db)


Customers = Annotated[CustomerService, Depends(get_customer_service)]


@admin_router.post(
    "", response_model=CustomerAdmin, status_code=status.HTTP_201_CREATED, responses=CONFLICT
)
def create_customer(data: CustomerCreate, customers: Customers) -> Customer:
    """Customers are also added automatically by their first booking."""
    return customers.create_customer(data)


@admin_router.get("", response_model=Page[CustomerAdmin])
def list_customers(
    customers: Customers,
    page: Pagination,
    search: Annotated[
        str | None, Query(max_length=100, description="Part of the name, email or mobile number")
    ] = None,
) -> dict:
    items, total = customers.list_customers(search=search, limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.get("/{customer_id}", response_model=CustomerAdmin, responses=NOT_FOUND)
def get_customer(customer_id: PathId, customers: Customers) -> Customer:
    """For this customer's booking history, use `GET /admin/bookings?customer_id=...`."""
    return customers.get_customer(customer_id)


@admin_router.patch("/{customer_id}", response_model=CustomerAdmin, responses=NOT_FOUND)
def update_customer(customer_id: PathId, data: CustomerUpdate, customers: Customers) -> Customer:
    """Everything but the email: it is the customer's login, so nobody can change it."""
    return customers.update_customer(customer_id, data)
