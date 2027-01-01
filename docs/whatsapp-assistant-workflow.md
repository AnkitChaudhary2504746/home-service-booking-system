# WhatsApp AI Assistant: Workflow

## How a message is processed

```text
1. Customer sends a WhatsApp message
   Example: "I want to repair my kitchen tap."
        ↓
2. WhatsApp Cloud API
   Receives the message and sends it to our FastAPI webhook.
        ↓
3. FastAPI calls Gemini LLM
   Gemini understands the customer's message and decides what action is required.
        ↓
4. Gemini selects an API tool
   Example: list_services, get_free_times, create_booking.
        ↓
5. FastAPI executes the selected API
   Our Python code calls the existing backend API using HTTPX.
   Backend fetches or updates PostgreSQL data.
        ↓
6. API result goes back to Gemini
   Gemini converts the actual API result into a natural-language response.
        ↓
7. Response sent to WhatsApp
   Customer receives the answer in the WhatsApp chat.
```

## How a customer books

| Step | Customer | System |
|---|---|---|
| 1 | "My kitchen tap is leaking" | The AI gets your service list from the API and suggests **Tap repair** with the real price |
| 2 | "Yes, tomorrow morning" | The API returns the free times, and the AI shows them |
| 3 | Picks 10:00 | The assistant asks for their email address |
| 4 | Sends their email | The API emails a 6-digit code |
| 5 | Sends the code | The API checks it, and the chat is now logged in for 30 days |
| 6 | Sends name, mobile number and address | The assistant shows a summary and asks "Shall I book this?" |
| 7 | "Yes" | The API checks the time again, chooses a provider and saves the booking |
| 8 | Receives the **Booking ID** | The booking is in your admin panel |
