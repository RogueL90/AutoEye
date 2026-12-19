"""Explicit offline registration policy; local processes establish no public listing."""

from uagents_core.registration import AgentRegistrationPolicy


class LocalOnlyRegistration(AgentRegistrationPolicy):
    async def register(
        self, agent_identifier, identity, protocols, endpoints, metadata=None
    ):
        return None
