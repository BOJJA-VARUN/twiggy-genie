# Twiggy Genie - System Architecture

## Overview

Twiggy Genie separates the user interface, conversational
agent, MCP server, commerce logic and database into
independent components.

## Architecture Diagram

```mermaid
flowchart TD
    U[Customer] --> F[Web Frontend]
    F --> W[FastAPI Web Application]
    W --> A[Genie Agent]
    W --> M[MCP Server]
    A --> G[Safety Guardrails]
    G --> M
    M --> C[Commerce API]
    C --> D[(SQLite Database)]
    C --> S[Delivery Simulation Worker]
    S --> D
```

## Components

### 1. Frontend

Built using HTML, CSS and JavaScript.

Provides restaurant browsing, menu selection, cart
management, customer details, voice commands,
conversational ordering and order tracking.

### 2. Web Application

Location: web/

Manages customer sessions, guest checkout, streamed
chat responses and browser-to-backend communication.

### 3. Genie Agent

Location: agent/

Uses deterministic intent parsing, food discovery,
conversation state and confirmation guardrails.

The deployed application operates in mock mode without
requiring paid LLM API credits.

### 4. MCP Server

Location: mcp_server/

Provides authenticated tools for restaurant discovery,
menu retrieval, cart management, order preview,
placement, tracking and cancellation.

Uses Streamable HTTP transport.

### 5. Commerce API

Location: backend/

Implements restaurant queries, user profiles, carts,
orders, address management and delivery simulation.

Server-side validation provides an additional safety
layer independently of the conversational agent.

### 6. Database

SQLite stores:

- Restaurants and dishes
- User profiles and authentication records
- Shopping carts
- Order confirmations
- Orders and order items
- Customer addresses
- Delivery partners
- Delivery assignments
- Order locations

### 7. Background Delivery Worker

Simulates order processing and delivery partner
assignment.

Order lifecycle:

PLACED -> ACCEPTED -> PREPARING ->
OUT_FOR_DELIVERY -> DELIVERED

Eligible orders can also transition to CANCELLED.

## Safety and Security

- Per-user bearer token authentication
- Session isolation
- Server-side dietary and allergen checks
- Budget validation
- Closed restaurant restrictions
- Explicit user confirmation before placing orders
- Double confirmation for orders above INR 2,000
- Expiring and single-use confirmation IDs
- Confirmation invalidation when cart or delivery
  address changes
- Restaurant descriptions treated as untrusted data
- Ownership validation for orders and addresses

## Order Processing Flow

1. Customer enters a text or voice request.
2. Agent extracts relevant food preferences.
3. MCP tools query the Commerce API.
4. Compatible dishes are presented.
5. Customer selects dishes and reviews the cart.
6. A fresh order preview is generated.
7. Customer explicitly confirms the order.
8. Commerce API validates and places the demo order.
9. Background worker simulates preparation and delivery.
10. Customer can track the simulated order.

## Performance Optimizations

- Compressed WebP food images
- Short-lived menu caching
- Reduced redundant API requests
- Background polling during active deliveries
- Cached terminal order tracking results

Checkout validation continues to use authoritative
backend data rather than cached menu prices.

## Cloud Deployment

Vercel hosts the static frontend.

Render hosts the containerized Python services,
including the Commerce API, MCP server and web layer.

The frontend forwards application API requests through
configured Vercel rewrites.

Free hosting may experience cold starts, service
interruptions and non-persistent local storage.

## Design Trade-offs

SQLite simplifies the demonstration and local setup.

The deterministic mock agent avoids paid model usage
but has more limited language understanding than a
general-purpose language model.

The delivery system is a simulation rather than an
integration with real restaurants or delivery services.

## Bonus Architecture

The web layer implements browser speech recognition and synthesis,
Hinglish normalization, temporary shared group-cart invitations,
and contextual meal suggestions. Group guests can add compatible
dishes but cannot confirm orders or access private customer details.

All group cart changes reuse authenticated commerce validation.
Weather lookup is optional and falls back to time-based suggestions
when unavailable.

See BONUS_FEATURES.md for further details.

