"""Dense grids should not consume a sheet budget to explore avoidable turns."""
from app.services.generators.orthogonal_annotation_route import AnnotationSearchBudget, route_orthogonal_annotation


def test_goal_directed_dense_leaders_keep_the_shortest_single_bend_path():
    obstacles = tuple((i, i + 15, i + 1, i + 16) for i in range(20, 62, 2))
    for end in ((90., 80.), (80., 90.)):
        budget = AnnotationSearchBudget(max_expansions=500)
        result = route_orthogonal_annotation(
            ((10., 10.),), end, bounds=(0., 0., 100., 100.), obstacles=obstacles,
            goal_directed_ties=True, estimate_bends=True, search_budget=budget,
        )
        assert result in (((10., 10.), (10., end[1]), end), ((10., 10.), (end[0], 10.), end))
        assert 0 < budget.expansions < 500
