"""Tests for the LineCommands behavior: moving and duplicating lines"""

from __future__ import annotations

import pytest
from Qt import QtGui
from Qt.QtTest import QTest

from QCodeSitter.behaviors.line_commands import LineCommands
from QCodeSitter.cursors.state import CursorState
from tests.helpers import assert_tree_matches_fresh_parse, set_cursor_selection


def selections(editor) -> list[tuple[int, int]]:
    cursors, _ = editor.cursors.in_document_order()
    return [(c.anchor, c.position) for c in cursors]


@pytest.fixture
def lines(editor):
    return editor.get_behavior(LineCommands)


class TestMoveLines:
    def test_move_down_keeps_cursor_column(self, editor, lines):
        editor.setPlainText("a = 1\nb = 2\nc = 3")
        set_cursor_selection(editor, 2, 2)
        lines.move_lines(up=False)
        assert editor.toPlainText() == "b = 2\na = 1\nc = 3"
        assert selections(editor) == [(8, 8)]
        assert_tree_matches_fresh_parse(editor)

    def test_move_up_selection(self, editor, lines):
        editor.setPlainText("a\nbb\ncc\nd")
        set_cursor_selection(editor, 3, 6)
        lines.move_lines(up=True)
        assert editor.toPlainText() == "bb\ncc\na\nd"
        assert selections(editor) == [(1, 4)]

    def test_selection_ending_at_line_start_leaves_that_line(self, editor, lines):
        editor.setPlainText("a\nb\nc")
        set_cursor_selection(editor, 0, 2)
        lines.move_lines(up=False)
        assert editor.toPlainText() == "b\na\nc"

    def test_no_move_past_edge(self, editor, lines):
        editor.setPlainText("a\nb")
        set_cursor_selection(editor, 0, 0)
        lines.move_lines(up=True)
        assert editor.toPlainText() == "a\nb"

    def test_multi_cursor_touching_lines_move_together(self, editor, lines):
        editor.setPlainText("a\nb\nc\nd\ne")
        editor.cursors.replace_all(
            [CursorState(2, 2), CursorState(4, 4), CursorState(8, 8)]
        )
        lines.move_lines(up=True)
        assert editor.toPlainText() == "b\nc\na\ne\nd"
        assert selections(editor) == [(0, 0), (2, 2), (6, 6)]

    def test_undo_is_one_step(self, editor, lines):
        editor.setPlainText("a\nb\nc")
        set_cursor_selection(editor, 0, 0)
        lines.move_lines(up=False)
        editor.undo()
        assert editor.toPlainText() == "a\nb\nc"


class TestDuplicate:
    def test_duplicate_line_without_selection(self, editor, lines):
        editor.setPlainText("x = 1\ny")
        set_cursor_selection(editor, 3, 3)
        lines.duplicate()
        assert editor.toPlainText() == "x = 1\nx = 1\ny"
        assert selections(editor) == [(9, 9)]
        assert_tree_matches_fresh_parse(editor)

    def test_duplicate_selection_selects_the_copy(self, editor, lines):
        editor.setPlainText("foo(bar)")
        set_cursor_selection(editor, 4, 7)
        lines.duplicate()
        assert editor.toPlainText() == "foo(barbar)"
        assert selections(editor) == [(7, 10)]

    def test_duplicate_multi_cursor(self, editor, lines):
        editor.setPlainText("ab\ncd")
        editor.cursors.replace_all([CursorState(0, 1), CursorState(4, 4)])
        lines.duplicate()
        assert editor.toPlainText() == "aab\ncd\ncd"


def test_ctrl_shift_d_duplicates_line(qtbot, editor):
    editor.activateWindow()
    editor.setFocus()
    qtbot.waitUntil(editor.hasFocus)
    editor.setPlainText("x")
    QTest.keySequence(editor, QtGui.QKeySequence("Ctrl+Shift+D"))
    assert editor.toPlainText() == "x\nx"
