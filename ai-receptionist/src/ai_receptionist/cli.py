"""
CLI for the AI Receptionist.

Commands:
  ai-receptionist init          Interactive setup wizard
  ai-receptionist serve         Start the server
  ai-receptionist config show   Show current configuration
  ai-receptionist config set    Set a config value
  ai-receptionist config check  Verify all integrations are configured
  ai-receptionist calls         View recent call logs
  ai-receptionist calls <id>    View call details
  ai-receptionist appointments  List upcoming appointments
  ai-receptionist simulate      Simulate a call locally (no phone required)
  ai-receptionist test-sms      Send a test SMS
  ai-receptionist ngrok         Start ngrok tunnel and update webhook
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()


# ── Root Group ────────────────────────────────────────────────────────────────

@click.group()
@click.version_option(version="1.0.0", prog_name="AI Receptionist")
def cli():
    """AI Receptionist — automated inbound call handling for small businesses."""


# ── serve ─────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--host", default=None, help="Host to bind to (default: from .env)")
@click.option("--port", default=None, type=int, help="Port to listen on (default: from .env)")
@click.option("--reload", is_flag=True, help="Enable auto-reload for development")
@click.option("--log-level", default=None, help="Log level: DEBUG, INFO, WARNING, ERROR")
def serve(host, port, reload, log_level):
    """Start the AI Receptionist server."""
    _load_env()
    from ai_receptionist.config import get_settings
    settings = get_settings()

    actual_host = host or settings.host
    actual_port = port or settings.port
    actual_log = log_level or settings.log_level.value.lower()

    console.print(Panel.fit(
        f"[bold green]AI Receptionist[/bold green]\n"
        f"Business: [cyan]{settings.business_name}[/cyan]\n"
        f"Listening: [cyan]http://{actual_host}:{actual_port}[/cyan]\n"
        f"Public URL: [cyan]{settings.public_url or 'Not set — use ngrok'}[/cyan]",
        title="Starting Server",
    ))

    if not settings.public_url:
        console.print(
            "[yellow]Warning: PUBLIC_URL not set. Twilio won't be able to reach this server.\n"
            "Run [bold]ai-receptionist ngrok[/bold] to set up a tunnel.[/yellow]"
        )

    import uvicorn
    uvicorn.run(
        "ai_receptionist.main:app",
        host=actual_host,
        port=actual_port,
        reload=reload,
        log_level=actual_log,
    )


# ── config ────────────────────────────────────────────────────────────────────

@cli.group()
def config():
    """Manage configuration."""


@config.command("show")
@click.option("--secrets", is_flag=True, help="Show secret values (API keys, etc.)")
def config_show(secrets):
    """Show the current configuration."""
    _load_env()
    from ai_receptionist.config import get_settings
    settings = get_settings()

    def mask(val: str) -> str:
        if not val or secrets:
            return val or "[not set]"
        if len(val) <= 8:
            return "***"
        return val[:4] + "***" + val[-4:]

    table = Table(title="AI Receptionist Configuration", show_header=True)
    table.add_column("Setting", style="cyan", no_wrap=True)
    table.add_column("Value", style="white")

    rows = [
        ("Business Name", settings.business_name),
        ("Business Phone", settings.business_phone),
        ("Business Address", settings.business_address),
        ("Timezone", settings.business_timezone),
        ("Hours (Mon-Fri)", settings.business_hours_mon_fri),
        ("Hours (Sat)", settings.business_hours_sat),
        ("Hours (Sun)", settings.business_hours_sun),
        ("Operator Phone", settings.operator_phone),
        ("---", "---"),
        ("Twilio SID", mask(settings.twilio_account_sid)),
        ("Twilio Token", mask(settings.twilio_auth_token)),
        ("Twilio Number", settings.twilio_phone_number),
        ("---", "---"),
        ("Deepgram Key", mask(settings.deepgram_api_key)),
        ("Deepgram Model", settings.deepgram_model),
        ("ElevenLabs Key", mask(settings.elevenlabs_api_key)),
        ("ElevenLabs Voice", settings.elevenlabs_voice_id),
        ("Anthropic Key", mask(settings.anthropic_api_key)),
        ("Anthropic Model", settings.anthropic_model),
        ("---", "---"),
        ("Database URL", settings.database_url),
        ("Calendar Provider", settings.calendar_provider.value),
        ("Public URL", settings.public_url or "[not set]"),
        ("SMS Enabled", str(settings.enable_sms_confirmations)),
    ]

    for key, val in rows:
        if key == "---":
            table.add_section()
        else:
            table.add_row(key, val)

    console.print(table)


@config.command("check")
def config_check():
    """Check which integrations are properly configured."""
    _load_env()
    from ai_receptionist.config import get_settings
    settings = get_settings()
    checks = settings.is_configured()

    table = Table(title="Integration Status", show_header=True)
    table.add_column("Integration", style="cyan")
    table.add_column("Status", style="white")

    icons = {True: "[green]✓ Ready[/green]", False: "[red]✗ Not configured[/red]"}
    for name, ok in checks.items():
        table.add_row(name.title(), icons[ok])

    console.print(table)

    all_ok = all(checks.values())
    if all_ok:
        console.print("[green]All integrations are configured![/green]")
    else:
        missing = [k for k, v in checks.items() if not v]
        console.print(f"[yellow]Missing: {', '.join(missing)}[/yellow]")
        console.print("Run [bold]ai-receptionist init[/bold] to set up missing integrations.")


@config.command("set")
@click.argument("key")
@click.argument("value")
@click.option("--env-file", default=".env", help="Path to .env file")
def config_set(key, value, env_file):
    """Set a configuration value in the .env file."""
    env_path = Path(env_file)
    if not env_path.exists():
        env_path.touch()

    lines = env_path.read_text().splitlines()
    key_upper = key.upper()
    found = False

    for i, line in enumerate(lines):
        if line.startswith(f"{key_upper}=") or line.startswith(f"{key_upper} ="):
            lines[i] = f'{key_upper}="{value}"'
            found = True
            break

    if not found:
        lines.append(f'{key_upper}="{value}"')

    env_path.write_text("\n".join(lines) + "\n")
    console.print(f"[green]Set {key_upper} in {env_file}[/green]")


# ── init ──────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--env-file", default=".env", help="Path to write .env file")
def init(env_file):
    """Interactive setup wizard — configure your AI Receptionist."""
    console.print(Panel.fit(
        "[bold]AI Receptionist Setup Wizard[/bold]\n"
        "Configure your automated receptionist step by step.",
        title="Welcome",
    ))

    config_values = {}

    # Business info
    console.print("\n[bold cyan]── Business Information ──[/bold cyan]")
    config_values["BUSINESS_NAME"] = click.prompt("Business name", default="My Business")
    config_values["BUSINESS_PHONE"] = click.prompt("Business phone number", default="+15551234567")
    config_values["BUSINESS_ADDRESS"] = click.prompt("Business address", default="")
    config_values["BUSINESS_TIMEZONE"] = click.prompt("Timezone", default="America/New_York")
    config_values["BUSINESS_HOURS_MON_FRI"] = click.prompt("Hours Mon-Fri", default="9:00 AM - 5:00 PM")
    config_values["BUSINESS_HOURS_SAT"] = click.prompt("Hours Saturday", default="Closed")
    config_values["BUSINESS_HOURS_SUN"] = click.prompt("Hours Sunday", default="Closed")
    config_values["OPERATOR_PHONE"] = click.prompt("Transfer calls to (operator phone)", default="")

    # Twilio
    console.print("\n[bold cyan]── Twilio (Phone Provider) ──[/bold cyan]")
    console.print("Get credentials at https://console.twilio.com")
    config_values["TWILIO_ACCOUNT_SID"] = click.prompt("Twilio Account SID", default="")
    config_values["TWILIO_AUTH_TOKEN"] = click.prompt("Twilio Auth Token", default="", hide_input=True)
    config_values["TWILIO_PHONE_NUMBER"] = click.prompt("Twilio Phone Number", default="")

    # AI services
    console.print("\n[bold cyan]── AI Services ──[/bold cyan]")
    config_values["ANTHROPIC_API_KEY"] = click.prompt(
        "Anthropic API Key (claude.ai/settings)", default="", hide_input=True
    )
    config_values["DEEPGRAM_API_KEY"] = click.prompt(
        "Deepgram API Key (deepgram.com)", default="", hide_input=True
    )
    config_values["ELEVENLABS_API_KEY"] = click.prompt(
        "ElevenLabs API Key (elevenlabs.io)", default="", hide_input=True
    )

    # Calendar
    console.print("\n[bold cyan]── Calendar Integration ──[/bold cyan]")
    provider = click.prompt(
        "Calendar provider",
        type=click.Choice(["none", "calendly", "google_calendar", "square"]),
        default="none",
    )
    config_values["CALENDAR_PROVIDER"] = provider

    if provider == "calendly":
        config_values["CALENDLY_ACCESS_TOKEN"] = click.prompt("Calendly Access Token", hide_input=True)
        config_values["CALENDLY_USER_URI"] = click.prompt("Calendly User URI")
        config_values["CALENDLY_EVENT_TYPE_URI"] = click.prompt("Calendly Event Type URI")
    elif provider == "google_calendar":
        config_values["GOOGLE_CALENDAR_ID"] = click.prompt("Google Calendar ID", default="primary")
        config_values["GOOGLE_SERVICE_ACCOUNT_FILE"] = click.prompt(
            "Service account JSON file path", default="google-service-account.json"
        )
    elif provider == "square":
        config_values["SQUARE_ACCESS_TOKEN"] = click.prompt("Square Access Token", hide_input=True)
        config_values["SQUARE_ENVIRONMENT"] = click.prompt(
            "Square environment", type=click.Choice(["sandbox", "production"]), default="sandbox"
        )
        config_values["SQUARE_LOCATION_ID"] = click.prompt("Square Location ID")
        config_values["SQUARE_SERVICE_ID"] = click.prompt("Square Service Variation ID")

    # Server
    console.print("\n[bold cyan]── Server ──[/bold cyan]")
    config_values["PORT"] = str(click.prompt("Server port", default=8000, type=int))
    config_values["PUBLIC_URL"] = click.prompt(
        "Public URL (ngrok URL for dev, or your domain for prod)", default=""
    )

    # Write .env file
    env_path = Path(env_file)
    lines = []
    for key, value in config_values.items():
        if value:
            lines.append(f'{key}="{value}"')

    env_path.write_text("\n".join(lines) + "\n")
    console.print(f"\n[green]Configuration saved to {env_file}[/green]")
    console.print("\nNext steps:")
    console.print("  1. Run [bold]ai-receptionist config check[/bold] to verify")
    console.print("  2. Run [bold]ai-receptionist serve[/bold] to start")
    console.print("  3. Configure your Twilio number to POST to:")
    console.print(f"     [cyan]{config_values.get('PUBLIC_URL', 'YOUR_URL')}/incoming-call[/cyan]")


# ── calls ─────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--limit", default=20, help="Number of calls to show")
@click.argument("call_id", required=False)
def calls(limit, call_id):
    """View recent call logs. Pass a call ID for full details."""
    _load_env()

    async def _run():
        from ai_receptionist.db.repository import CallLogRepository, init_db, get_session_factory
        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            repo = CallLogRepository(session)
            if call_id:
                call = await repo.get_by_id(call_id)
                if not call:
                    console.print(f"[red]Call {call_id} not found[/red]")
                    return
                console.print(Panel(
                    f"[bold]Call ID:[/bold] {call.id}\n"
                    f"[bold]SID:[/bold] {call.call_sid}\n"
                    f"[bold]From:[/bold] {call.from_number}\n"
                    f"[bold]Status:[/bold] {call.status.value}\n"
                    f"[bold]Duration:[/bold] {call.duration_seconds}s\n"
                    f"[bold]Started:[/bold] {call.started_at}\n\n"
                    f"[bold]Summary:[/bold]\n{call.summary or 'N/A'}\n\n"
                    f"[bold]Transcript:[/bold]\n{call.transcript or 'N/A'}",
                    title="Call Details",
                ))
            else:
                recent = await repo.recent_calls(limit=limit)
                table = Table(title=f"Recent Calls (last {limit})")
                table.add_column("ID", style="dim")
                table.add_column("From")
                table.add_column("Status")
                table.add_column("Duration")
                table.add_column("Started")
                for c in recent:
                    status_color = {"completed": "green", "active": "yellow", "transferred": "blue", "failed": "red"}.get(c.status.value, "white")
                    table.add_row(
                        c.id[:8],
                        c.from_number,
                        f"[{status_color}]{c.status.value}[/{status_color}]",
                        f"{c.duration_seconds or 0}s",
                        str(c.started_at)[:16] if c.started_at else "",
                    )
                console.print(table)

    asyncio.run(_run())


# ── appointments ──────────────────────────────────────────────────────────────

@cli.command()
@click.option("--phone", default=None, help="Filter by customer phone number")
def appointments(phone):
    """List upcoming appointments."""
    _load_env()

    async def _run():
        from datetime import datetime, timezone
        from sqlalchemy import select
        from ai_receptionist.db.repository import AppointmentRepository, CustomerRepository, init_db, get_session_factory
        from ai_receptionist.db.models import Appointment, AppointmentStatus

        await init_db()
        factory = get_session_factory()
        async with factory() as session:
            if phone:
                customer_repo = CustomerRepository(session)
                customer = await customer_repo.get_by_phone(phone)
                if not customer:
                    console.print(f"[yellow]No customer found with phone {phone}[/yellow]")
                    return
                appt_repo = AppointmentRepository(session)
                appts = await appt_repo.get_upcoming_for_customer(customer.id)
            else:
                result = await session.execute(
                    select(Appointment)
                    .where(
                        Appointment.scheduled_at >= datetime.now(timezone.utc),
                        Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED]),
                    )
                    .order_by(Appointment.scheduled_at)
                    .limit(50)
                )
                appts = list(result.scalars().all())

            if not appts:
                console.print("[yellow]No upcoming appointments found.[/yellow]")
                return

            table = Table(title="Upcoming Appointments")
            table.add_column("ID", style="dim")
            table.add_column("Service")
            table.add_column("Scheduled")
            table.add_column("Status")
            table.add_column("Provider")

            for a in appts:
                table.add_row(
                    a.id[:8],
                    a.service_type,
                    a.scheduled_at.strftime("%a %b %d %I:%M %p"),
                    a.status.value,
                    a.provider or "internal",
                )
            console.print(table)

    asyncio.run(_run())


# ── simulate ──────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--phone", default="+15559999999", help="Simulated caller phone number")
@click.option("--name", default="Test Caller", help="Simulated caller name")
def simulate(phone, name):
    """
    Simulate a call conversation locally (text-only, no audio required).
    Useful for testing the agent without Twilio/Deepgram/ElevenLabs.
    """
    _load_env()
    console.print(Panel.fit(
        f"[bold]Call Simulation[/bold]\n"
        f"Simulated caller: {name} ({phone})\n"
        f"Type your messages. Press Ctrl+C to end.",
        title="AI Receptionist Simulator",
    ))

    async def _run():
        from ai_receptionist.db.repository import init_db, get_session_factory
        from ai_receptionist.config import get_settings
        from ai_receptionist.agent.prompts import build_system_prompt
        from ai_receptionist.agent.tools import TOOL_DEFINITIONS
        from ai_receptionist.agent.tool_executor import ToolExecutor
        import anthropic

        await init_db()
        settings = get_settings()
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        system = build_system_prompt()
        messages = []
        factory = get_session_factory()

        async with factory() as session:
            executor = ToolExecutor(
                session=session,
                call_id="simulate-001",
                caller_phone=phone,
            )

            # Greet
            greeting = (
                f"Thank you for calling {settings.business_name}! "
                f"How can I help you today?"
            )
            console.print(f"\n[bold green]Receptionist:[/bold green] {greeting}\n")

            while True:
                try:
                    user_input = click.prompt(f"[{name}]", prompt_suffix="> ")
                except (click.Abort, EOFError, KeyboardInterrupt):
                    break

                messages.append({"role": "user", "content": user_input})

                # Run Claude
                iteration = 0
                while iteration < 10:
                    iteration += 1
                    response = await client.messages.create(
                        model=settings.anthropic_model,
                        max_tokens=512,
                        system=system,
                        messages=messages,
                        tools=TOOL_DEFINITIONS,
                    )

                    text_blocks = [b for b in response.content if b.type == "text"]
                    tool_blocks = [b for b in response.content if b.type == "tool_use"]
                    response_text = " ".join(b.text for b in text_blocks)

                    if response.stop_reason == "end_turn" or not tool_blocks:
                        break

                    # Execute tools
                    tool_results = []
                    for tool_use in tool_blocks:
                        console.print(f"  [dim]→ Tool: {tool_use.name}({json.dumps(tool_use.input, indent=2)})[/dim]")
                        result = await executor.execute(tool_use.name, tool_use.input)
                        console.print(f"  [dim]← Result: {result[:200]}[/dim]")
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": tool_use.id,
                            "content": result,
                        })

                    messages.append({"role": "assistant", "content": response.content})
                    messages.append({"role": "user", "content": tool_results})

                if response_text:
                    console.print(f"\n[bold green]Receptionist:[/bold green] {response_text}\n")
                    messages.append({"role": "assistant", "content": response_text})

                if executor.should_transfer:
                    console.print(f"[bold yellow]→ Call would be transferred to {executor.transfer_to}[/bold yellow]")
                    break
                if executor.should_end:
                    break

    asyncio.run(_run())


# ── test-sms ──────────────────────────────────────────────────────────────────

@cli.command("test-sms")
@click.argument("to_number")
@click.option("--message", default="This is a test SMS from your AI Receptionist!", help="SMS message")
def test_sms(to_number, message):
    """Send a test SMS to verify Twilio is configured correctly."""
    _load_env()
    from ai_receptionist.config import get_settings
    settings = get_settings()

    if not (settings.twilio_account_sid and settings.twilio_auth_token):
        console.print("[red]Twilio not configured. Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN.[/red]")
        sys.exit(1)

    try:
        from twilio.rest import Client
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        msg = client.messages.create(
            body=message,
            from_=settings.twilio_phone_number,
            to=to_number,
        )
        console.print(f"[green]SMS sent! SID: {msg.sid}[/green]")
    except Exception as e:
        console.print(f"[red]SMS failed: {e}[/red]")
        sys.exit(1)


# ── ngrok ─────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--port", default=None, type=int, help="Port to tunnel (default: from .env)")
@click.option("--update-twilio", is_flag=True, help="Automatically update Twilio webhook URL")
def ngrok(port, update_twilio):
    """Start an ngrok tunnel and optionally update the Twilio webhook."""
    _load_env()
    from ai_receptionist.config import get_settings
    settings = get_settings()
    actual_port = port or settings.port

    console.print(f"[yellow]Starting ngrok tunnel on port {actual_port}...[/yellow]")
    console.print("[dim]Install ngrok: https://ngrok.com/download[/dim]")

    import subprocess
    proc = subprocess.Popen(
        ["ngrok", "http", str(actual_port), "--log=stdout", "--log-format=json"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    # Wait for ngrok to start and get the URL
    import time
    import httpx as _httpx

    time.sleep(2)
    try:
        resp = _httpx.get("http://localhost:4040/api/tunnels", timeout=5)
        tunnels = resp.json().get("tunnels", [])
        https_tunnel = next((t for t in tunnels if t["proto"] == "https"), None)
        if https_tunnel:
            public_url = https_tunnel["public_url"]
            console.print(f"[green]ngrok URL: {public_url}[/green]")
            console.print(f"[green]Incoming call webhook: {public_url}/incoming-call[/green]")

            if update_twilio and settings.twilio_account_sid:
                _update_twilio_webhook(settings, public_url)
        else:
            console.print("[yellow]No HTTPS tunnel found. Check ngrok status at http://localhost:4040[/yellow]")
    except Exception as e:
        console.print(f"[yellow]Could not get ngrok URL automatically: {e}[/yellow]")
        console.print("Check http://localhost:4040 for your tunnel URL.")

    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()


def _update_twilio_webhook(settings, public_url: str) -> None:
    """Update the Twilio phone number webhook to point to our server."""
    try:
        from twilio.rest import Client
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        numbers = client.incoming_phone_numbers.list(phone_number=settings.twilio_phone_number)
        if numbers:
            numbers[0].update(voice_url=f"{public_url}/incoming-call")
            console.print(f"[green]Twilio webhook updated to {public_url}/incoming-call[/green]")
        else:
            console.print("[yellow]Could not find Twilio phone number to update.[/yellow]")
    except Exception as e:
        console.print(f"[yellow]Could not update Twilio webhook: {e}[/yellow]")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_env():
    """Load .env file if it exists."""
    from dotenv import load_dotenv
    env_file = Path(".env")
    if env_file.exists():
        load_dotenv(env_file)


if __name__ == "__main__":
    cli()
