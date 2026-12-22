
import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from backend.app.api.commerce import router as commerce_router
from backend.app.api.auth import router as auth_router
from backend.app.api.cart import router as cart_router
from backend.app.api.orders import router as orders_router
from backend.app.api.addresses import router as addresses_router

from backend.app.api.auth import initialize_auth
from backend.app.init_cart import initialize_cart
from backend.app.init_orders import initialize_orders
from backend.app.init_delivery import initialize_delivery
from backend.app.init_addresses import initialize_addresses
from backend.app.services.order_worker import order_worker
from backend.app.init_order_locations import initialize_order_locations

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_auth()
    initialize_cart()
    initialize_orders()
    initialize_delivery()
    initialize_addresses()
    initialize_order_locations()

    worker_task = asyncio.create_task(order_worker())

    print("Automatic background order processing enabled")

    try:
        yield

    finally:
        worker_task.cancel()

        with suppress(asyncio.CancelledError):
            await worker_task

        print("Background order worker stopped")


app = FastAPI(
    title="Twiggy Genie API",
    description="Restaurant discovery and food ordering platform",
    version="1.0.0",
    lifespan=lifespan,
    swagger_ui_parameters={
        "persistAuthorization": True
    }
)

app.include_router(commerce_router)
app.include_router(auth_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(addresses_router)


@app.get("/health")
def health():
    return {"status": "healthy"}
