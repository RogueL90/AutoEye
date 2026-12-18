"""AutoEye Parking Guard. Importing the package starts no workers and opens no files.

Integration surface used by the shared agent factory and worker:
  HANDLERS    {(role, kind): async handler(ctx, job)}; empty until B wires its job handlers.
  public_demo async (role, text) -> str for unpaired Chat Protocol users.
"""

HANDLERS: dict = {}


async def public_demo(role, text):
    from .samples import public_demo as demo

    return await demo(role, text)
