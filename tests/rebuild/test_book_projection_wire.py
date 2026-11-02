from bridge.native_book_projection import NativeBookProjection
from bridge.nt_to_mmrs import parse_native_book


def test_bounded_projection_only_converts_native_fields():
    book = NativeBookProjection(dict(bids=[('99','2')], asks=[('101','3')],
                                    midpoint=100, best_bid='99', best_ask='101'))
    assert parse_native_book(book, 1) == ([('99','2')], [('101','3')])
    assert str(book.midpoint()) == '100'
