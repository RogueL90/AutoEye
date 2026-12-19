"""AutoEye Parking Guard. Importing the package starts no workers and opens no files."""


async def public_demo(role, text):
    """Entry point used by A's shared uAgent factory; public fixture data only."""
    from .public import public_demo as calculate

    return await calculate(role, text)


from .handlers import HANDLERS


def public_chat_protocol(role):
    from .agents import create_chat_protocol

    return create_chat_protocol(role)


def install_agent(agent, role):
    """Attach domain maintenance to A's shared factory without starting anything on import."""
    role_name = getattr(role, "value", role)
    if role_name == "camera":
        from .capture import STOP

        STOP.clear()

        @agent.on_event("shutdown")
        async def stop_recorders(ctx):
            import asyncio
            from .handlers import TASKS

            STOP.set()
            for thread in list(TASKS.values()):
                await asyncio.to_thread(thread.join, 10)

    @agent.on_interval(period=1.0)
    async def parking_maintenance(ctx):
        from .handlers import maintain
        from autoeye.core.worker import db_ready

        if db_ready():
            await maintain(role_name)
