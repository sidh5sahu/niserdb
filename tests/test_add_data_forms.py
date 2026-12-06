"""add_data GET for every workflow branch with seeded choice data;
each branch should render (200) instead of crashing on empty choices."""

import pytest

import app as app_module
from tests import factories

WORKFLOWS = [k for k in app_module.workflow_model_map if k != "Elog"]


@pytest.mark.parametrize("workflow_name", WORKFLOWS)
def test_add_data_get_each_workflow(app_env, auth_client, workflow_name):
    """GET /add_data: 200/302 per workflow; Kapton Gluing and GIPHT raise."""
    with app_env.app.app_context():
        factories.seed_parents(app_env)
        app_env.db.session.commit()
    if workflow_name == "Kapton Gluing":
        # cooling_point.choices = [5, 6] (raw ints) breaks WTForms 3.3
        # rendering: recorded current behavior, not fixed here.
        with pytest.raises(AttributeError):
            auth_client.get(f"/add_data?workflow_name={workflow_name}")
        return
    if workflow_name == "Noise Test GIPHT":
        # Known gotcha: no branch sets `form`; unknown name falls through
        # to the render using the unbound local (key is "Noise Test Gipht").
        with pytest.raises(UnboundLocalError):
            auth_client.get(f"/add_data?workflow_name={workflow_name}")
        return
    resp = auth_client.get(f"/add_data?workflow_name={workflow_name}")
    assert resp.status_code in (200, 302)
