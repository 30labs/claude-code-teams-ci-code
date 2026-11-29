import pytest

from stats import mean, median


def test_mean_basic():
    assert mean([1, 2, 3, 4]) == 2.5


def test_mean_empty_raises():
    with pytest.raises(ValueError, match="mean"):
        mean([])


def test_median_odd_length():
    assert median([3, 1, 2]) == 2


def test_median_even_length_averages_middle_pair():
    assert median([4, 1, 3, 2]) == 2.5


def test_median_single_value():
    assert median([7]) == 7


def test_median_unsorted_with_duplicates():
    assert median([5, 1, 5, 2, 5]) == 5


def test_median_negative_values():
    assert median([-3, -1, -2]) == -2


def test_median_does_not_modify_input():
    values = [3, 1, 2]
    median(values)
    assert values == [3, 1, 2]


def test_median_empty_raises():
    with pytest.raises(ValueError, match="median"):
        median([])
