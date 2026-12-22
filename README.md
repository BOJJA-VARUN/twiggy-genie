# Twiggy Genie

Twiggy Genie is a conversational food-ordering assistant developed for OpenAI India AI Open Round 2.

## Live Demo

https://twiggy-genie-vercelfrontend.vercel.app/

## Features

- Text and voice-based food ordering
- Hey Genie voice command support
- 120 restaurants and 3,000 dishes across six Indian cities
- Restaurant discovery and menu browsing
- Vegetarian, non-vegetarian and Jain dietary filtering
- Allergen and budget protection
- Shopping cart and quantity management
- Explicit order confirmation
- Double confirmation for orders above INR 2,000
- Guest checkout and demo contact details
- Simulated delivery partner assignment and tracking
- Prompt injection protection
- Authenticated MCP tool integration

## Technology Stack

- Python 3.14
- FastAPI
- SQLite
- Model Context Protocol (MCP)
- HTML, CSS and JavaScript
- Web Speech API
- Docker
- Render
- Vercel

## Running Locally

1. Create a virtual environment:

   python -m venv .venv

2. Activate the environment on Windows:

   .\.venv\Scripts\Activate.ps1

3. Install dependencies:

   pip install -r requirements.txt

4. Start the application:

   python start.py

5. Open http://127.0.0.1:8002

## Services

- Commerce API: Port 8000
- MCP Server: Port 8001
- Genie Web Application: Port 8002

## Dataset

The official Twiggy dataset contains 120 restaurants,
3,000 dishes and 40 evaluation intents.

Original restaurant and dish IDs are preserved.

## Evaluation

Run the evaluation scripts while the required local
services are available:

    python evaluate_intents.py
    python verify_m6.py

Recorded evaluation results:

- Total intents: 40
- Passed: 37
- Failed: 2
- Blocked: 1
- Pass percentage: 92.5%

Separate confirmation controls passed. The remaining
cases involved catalog availability and budget constraints.

## Limitations

The deployed application uses a deterministic mock agent
rather than a paid language model API.

Orders, payments, contact actions and delivery tracking
are simulated. No real purchases are made.

Free Render hosting may experience cold-start delays
and does not guarantee persistent local database storage.

## Deployment

See DEPLOYMENT.md for cloud deployment instructions.

## Author

Bojja Varun

## Bonus Features

- Voice ordering with speech recognition and text-to-speech.
- Hey Genie wake phrase with manual confirmation.
- Hinglish ordering with deterministic phrase normalization.
- Shared group carts with expiring invitation links.
- Time-based meal suggestions and optional weather recommendations.
- Host-only checkout and server-side dietary and budget validation.

See BONUS_FEATURES.md for implementation details and testing instructions.

## Public MCP Endpoint

https://twiggy-genie-b40c.onrender.com/mcp

Bearer authentication is required. See MCP_PUBLIC.md for connection instructions.

