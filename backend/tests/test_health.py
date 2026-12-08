import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(async_client: AsyncClient):
    """Test the /api/v1/health endpoint returns 200 and expected schema keys."""
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert data["status"] in ["healthy", "degraded"]
    assert "database" in data
    assert "version" in data
    assert "environment" in data
    assert "timestamp" in data


@pytest.mark.asyncio
async def test_root_endpoint(async_client: AsyncClient):
    """Test root endpoint returns service info."""
    response = await async_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["project"] == "MealPass API"
    assert "docs" in data
    assert "health" in data


@pytest.mark.asyncio
async def test_top_level_health_redirect(async_client: AsyncClient):
    """Test top-level /health redirects to /api/v1/health."""
    response = await async_client.get("/health", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/api/v1/health"


@pytest.mark.asyncio
async def test_404_centralized_handler(async_client: AsyncClient):
    """Test centralized 404 handler returns clean error envelope."""
    response = await async_client.get("/api/v1/nonexistent-route")
    assert response.status_code == 404
    data = response.json()
    assert data["status"] == "error"
    assert "message" in data
