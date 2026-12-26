# Quick Start Guide

Get up and running with Organize It in 5 minutes!

## What is Organize It?

Organize It is a web application designed to help you plan and organize your trips. Whether you're planning a weekend getaway or a month-long adventure, Organize It helps you keep track of:

- **Accommodations** (Stays)
- **Activities** (Experiences)
- **Restaurants** (Meals)
- **Transportation** (Transfers)
- **Important links and notes**

## Core Concepts

### Trips

A **Trip** is the main container for your travel plans. Each trip has:

- Start and end dates
- A cover image
- A collection of days (auto-generated from dates)
- Events organized by day

### Days

**Days** are automatically created based on your trip dates. Each day can contain:

- Multiple events (experiences, meals, transfers)
- One accommodation (stay)

### Events

**Events** are the activities in your itinerary. There are four types:

1. **Stays** - Hotels, apartments, hostels
2. **Experiences** - Museums, tours, walks, attractions
3. **Meals** - Restaurants, cafes, food experiences
4. **Transfers** - Flights, trains, car rentals, moving between locations

## Your First Trip in 5 Minutes

### Step 1: Create an Account

1. Navigate to [http://localhost:8000](http://localhost:8000)
2. Click **Sign Up**
3. Enter your email and password
4. Verify your email (in development, check the console)
5. Log in

![Login page with Sign in with Google button](../assets/screenshots/login.png)

!!! tip "Sign in with Google"
    You can also skip the form and use **Sign in with Google** on the login and
    signup pages. Google's verified email is trusted, so no separate email
    verification is needed. If you already have an email/password account with
    the same address, the Google login links to it automatically.

### Step 2: Create Your First Trip

1. Click **Create a new trip**
2. Fill in the details:
   - Trip name (e.g., "Rome Weekend")
   - Destination (e.g., "Rome, Italy")
   - Start date
   - End date
   - Optional: Add a cover image or search Unsplash / Wikimedia Commons
3. Click **Save**

Days will be automatically created for each date in your trip!

!!! tip "Two ways to create a trip"
    If you have your own AI API key configured, **Create a new trip** opens a menu with two options:

    - **Standard setup** — the single form described above
    - **Guided setup** — a three-step wizard that handles multi-stage trips, drafts a day-by-day itinerary with AI and searches accommodation for each stage

    Pick the guided setup for a trip you haven't planned yet. See the [Guided Setup guide](../user-guide/wizard.md).

!!! info "Getting a free AI key"
    All AI features — including the guided setup — need **your own API key**. Both supported providers have a free tier:

    - **Google Gemini** — create a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
    - **Mistral AI** — create a key at [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys/)

    Paste the key into **Account Settings → AI suggestions**. Step-by-step instructions are in the [AI Suggestions guide](../user-guide/suggestions.md#getting-a-free-api-key).

### Step 3: Add a Stay

1. Navigate to your trip
2. In the **Where to Sleep** card, click **+ Stay** (you can also search on Stay22)
3. Enter accommodation details:
   - Name (e.g., "Hotel Colosseo")
   - Address
   - Check-in time
   - Check-out time
4. Click **Save**

!!! tip
    Stays can span multiple consecutive days. Just set the start and end days!

### Step 4: Add Activities

1. Click **Add Experience**
2. Enter details:
   - Name (e.g., "Visit Colosseum")
   - Time
   - Duration
   - Location
   - Notes
3. Click **Save**

!!! tip "Enter the basics, then enrich"
    You only need a name and address to get started. Once saved, click **Enrich** on the stay or event card to auto-fill the website, phone number and opening hours from Google Places (requires a Google Places API key). See the [Experiences guide](../user-guide/experiences.md#google-places-enrichment) for details.

Repeat for meals and other activities!

### Step 5: Add Transportation

1. In the **How to Get There** card, click **+ Add**
2. Choose the transfer type:
   - **Arrival** - Getting to your first stay
   - **Departure** - Leaving your last stay
3. Fill in details:
   - Transport mode (flight, train, car, etc.)
   - Departure and arrival times
   - Notes (confirmation number, seat, etc.)
4. Click **Save**

### Step 6: View Your Itinerary

Your trip is now organized! You can:

- View all events in the **List** or **Map** tab (with day/type filters, clustering, and bidirectional pin selection)
- Click **Explore & AI** on the trip page (desktop) for the full-screen map workbench with place search and AI suggestions
- See events organized by day and click any event to view full details
- Edit, reorder, or delete events as needed
- Mark favorite trips with a star

## What's Next?

Now that you have your first trip set up, explore:

- [Your First Trip Tutorial](first-trip.md) - A detailed walkthrough
- [User Guide](../user-guide/trips.md) - In-depth documentation
- [FAQ](../faq.md) - Common questions

## Tips & Tricks

!!! tip "Use Google Places"
    Enable Google Places API to auto-fill restaurant and attraction details

!!! tip "Cover Image Search"
    Search Unsplash (with Wikimedia Commons fallback) for cover images directly from the trip form

!!! tip "Trip Statuses"
    Trips automatically update their status based on dates:
    - **Not Started** - Future trips
    - **Impending** - Starting within 30 days
    - **In Progress** - Currently happening
    - **Completed** - Past trips
    - **Archived** - Manually archived

!!! tip "Unpaired Events"
    You can create events without assigning them to a day. They'll appear in the "Unpaired Events" section and can be assigned later.

## Need Help?

- Check the [FAQ](../faq.md) for common questions
- Read the detailed [User Guide](../user-guide/trips.md)
- Report issues on [GitHub](https://github.com/applewebbo/organize_it/issues)

Happy planning! ✈️
