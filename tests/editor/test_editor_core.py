"""
Integration tests for core CodeEditor functionality.

Tests basic text operations, cursor movement, undo, and document management.
The clipboard and drop tests are in test_clipboard.py.
"""

from __future__ import annotations

import itertools

import pytest
from Qt import QtCore, QtGui, QtWidgets

from QCodeSitter.behaviors.comment_toggle import CommentToggle
from QCodeSitter.cursors.state import CursorState
from QCodeSitter.gui_colors import gui_color
from tests.helpers import (
    assert_tree_matches_fresh_parse,
    menu_actions,
    set_cursor_position,
    set_cursor_selection,
    simulate_keypress,
)


class TestEditorBasicOperations:
    def test_insert_text(self, editor):
        editor.setPlainText("")
        for char in "Hello":
            simulate_keypress(editor, QtCore.Qt.Key.Key_H, char)
        assert editor.toPlainText() == "Hello"

    def test_insert_text_at_position(self, editor):
        editor.setPlainText("Hello World")
        set_cursor_position(editor, 5)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Comma, ",")
        assert editor.toPlainText() == "Hello, World"

    def test_insert_text_method_uses_current_cursor(self, editor):
        editor.setPlainText("abc")
        set_cursor_position(editor, 3)
        editor.insert_text("X")
        set_cursor_position(editor, 0)
        editor.insert_text("Y")
        assert editor.toPlainText() == "YabcX"

    def test_multiline_delete_reports_end_point(self, editor):
        """Deleting a selection across lines reports the right edit rows"""
        editor.setPlainText("a\nbb\ncc\nd")
        edits = []
        editor.document().byteContentsChange.connect(lambda *args: edits.append(args))
        cursor = editor.textCursor()
        cursor.setPosition(2)
        cursor.setPosition(8, cursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        start_byte, old_end_byte, new_end_byte, start, old_end, new_end = edits[-1]
        assert (start_byte, old_end_byte, new_end_byte) == (4, 16, 4)
        assert (start.row, start.column) == (1, 0)
        assert (old_end.row, old_end.column) == (3, 0)
        assert (new_end.row, new_end.column) == (1, 0)

    def test_option_updates_reach_editor(self, bare_editor):
        """Changing the options after the editor is shown changes how it edits"""
        simulate_keypress(bare_editor, QtCore.Qt.Key.Key_Tab)
        assert bare_editor.toPlainText() == "    "
        bare_editor.options["indent_using_tabs"] = True
        simulate_keypress(bare_editor, QtCore.Qt.Key.Key_Tab)
        assert bare_editor.toPlainText() == "    \t"

    def test_word_deletes(self, editor):
        editor.setPlainText("one two three")
        set_cursor_position(editor, 7)
        editor.delete(QtGui.QTextCursor.MoveOperation.PreviousWord)
        assert editor.toPlainText() == "one  three"
        editor.delete(QtGui.QTextCursor.MoveOperation.NextWord)
        assert editor.toPlainText() == "one three"
        assert_tree_matches_fresh_parse(editor)

    def test_colors_option(self, bare_editor):
        bare_editor.options["colors"] = {"bg": "#010203"}
        palette = bare_editor.palette()
        assert palette.color(QtGui.QPalette.ColorRole.Base) == QtGui.QColor("#010203")
        # Colors the theme doesn't set fall back to their defaults
        assert palette.color(QtGui.QPalette.ColorRole.Text) == gui_color({}, "fg")

    def test_backspace(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 5)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Backspace)
        assert editor.toPlainText() == "Hell"

    def test_backspace_at_start(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 0)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Backspace)
        assert editor.toPlainText() == "Hello"

    def test_delete_char(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 0)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Delete)
        assert editor.toPlainText() == "ello"

    def test_delete_at_end(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 5)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Delete)
        assert editor.toPlainText() == "Hello"

    def test_delete_selection(self, editor):
        editor.setPlainText("Hello World")
        set_cursor_selection(editor, 0, 5)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Backspace)
        assert editor.toPlainText() == " World"

    def test_insert_newline(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 5)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Return)
        assert editor.toPlainText() == "Hello\n"

    def test_replace_selection(self, editor):
        editor.setPlainText("Hello World")
        set_cursor_selection(editor, 6, 11)
        # Type "Python" to replace "World"
        for char in "Python":
            simulate_keypress(editor, QtCore.Qt.Key.Key_P, char)
        assert editor.toPlainText() == "Hello Python"


class TestCursorMovement:
    def test_move_left(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 3)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Left)
        assert editor.textCursor().position() == 2

    def test_move_right(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 2)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Right)
        assert editor.textCursor().position() == 3

    def test_move_up(self, editor):
        editor.setPlainText("Line 1\nLine 2")
        set_cursor_position(editor, 10)  # Middle of line 2
        simulate_keypress(editor, QtCore.Qt.Key.Key_Up)
        cursor = editor.textCursor()
        assert cursor.blockNumber() == 0

    def test_move_down(self, editor):
        editor.setPlainText("Line 1\nLine 2")
        set_cursor_position(editor, 3)  # Middle of line 1
        simulate_keypress(editor, QtCore.Qt.Key.Key_Down)
        cursor = editor.textCursor()
        assert cursor.blockNumber() == 1

    @pytest.mark.parametrize(
        ("key", "start", "end", "selected"),
        [
            (QtCore.Qt.Key.Key_Down, 10, 13, "e 2"),  # Middle of the last line
            (QtCore.Qt.Key.Key_Up, 3, 0, "Lin"),  # Middle of the first line
        ],
    )
    @pytest.mark.parametrize("shift", [False, True])
    def test_vertical_move_past_edge_goes_to_document_edge(
        self, editor, key, start, end, selected, shift
    ):
        editor.setPlainText("Line 1\nLine 2")
        set_cursor_position(editor, start)
        modifiers = (
            QtCore.Qt.KeyboardModifier.ShiftModifier
            if shift
            else QtCore.Qt.KeyboardModifier.NoModifier
        )
        simulate_keypress(editor, key, modifiers=modifiers)
        cursor = editor.textCursor()
        assert cursor.position() == end
        assert cursor.selectedText() == (selected if shift else "")

    def test_down_keeps_column_across_short_line(self, editor):
        editor.setPlainText("a" * 10 + "\n" + "b" * 4 + "\n" + "c" * 8)
        set_cursor_position(editor, 6)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Down)
        assert editor.textCursor().positionInBlock() == 4
        simulate_keypress(editor, QtCore.Qt.Key.Key_Down)
        assert editor.textCursor().positionInBlock() == 6

    def test_horizontal_move_resets_goal_column(self, editor):
        editor.setPlainText("a" * 10 + "\n" + "b" * 4 + "\n" + "c" * 8)
        set_cursor_position(editor, 6)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Down)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Left)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Down)
        assert editor.textCursor().positionInBlock() == 3

    def test_move_home(self, editor):
        editor.setPlainText("    Hello")
        set_cursor_position(editor, 8)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Home)
        # Smart home should go to first non-whitespace
        assert editor.textCursor().position() == 4

    def test_move_home_toggle(self, editor):
        """Home toggles between the first non-whitespace character and column 0"""
        editor.setPlainText("    Hello")
        set_cursor_position(editor, 4)  # At first non-ws
        simulate_keypress(editor, QtCore.Qt.Key.Key_Home)
        assert editor.textCursor().position() == 0

    def test_move_end(self, editor):
        editor.setPlainText("Hello\nWorld")
        set_cursor_position(editor, 0)
        simulate_keypress(editor, QtCore.Qt.Key.Key_End)
        assert editor.textCursor().position() == 5

    def test_move_word_right(self, editor):
        editor.setPlainText("Hello World")
        set_cursor_position(editor, 0)
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Right,
            modifiers=QtCore.Qt.KeyboardModifier.ControlModifier,
        )
        # Should be at or past "Hello"
        assert editor.textCursor().position() >= 5

    def test_move_word_left(self, editor):
        editor.setPlainText("Hello World")
        set_cursor_position(editor, 11)
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Left,
            modifiers=QtCore.Qt.KeyboardModifier.ControlModifier,
        )
        # Should be at start of "World"
        assert editor.textCursor().position() <= 6

    def test_select_with_shift(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 0)
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Right,
            modifiers=QtCore.Qt.KeyboardModifier.ShiftModifier,
        )
        cursor = editor.textCursor()
        assert cursor.hasSelection()
        assert cursor.selectedText() == "H"


class TestUndoRedo:
    def test_undo_insertion(self, editor):
        editor.setPlainText("")
        # Type "Hello" via keypresses
        for char in "Hello":
            simulate_keypress(editor, QtCore.Qt.Key.Key_H, char)
        assert editor.toPlainText() == "Hello"
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Z,
            modifiers=QtCore.Qt.KeyboardModifier.ControlModifier,
        )
        # Undo may undo all or part depending on edit block merging
        assert len(editor.toPlainText()) < 5

    def test_redo_insertion(self, editor):
        editor.setPlainText("")
        # Type a single character to make undo/redo predictable
        simulate_keypress(editor, QtCore.Qt.Key.Key_X, "X")
        assert editor.toPlainText() == "X"
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Z,
            modifiers=QtCore.Qt.KeyboardModifier.ControlModifier,
        )
        assert editor.toPlainText() == ""
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Y,
            modifiers=QtCore.Qt.KeyboardModifier.ControlModifier,
        )
        assert editor.toPlainText() == "X"

    def test_undo_deletion(self, editor):
        editor.setPlainText("Hello")
        set_cursor_position(editor, 5)
        simulate_keypress(editor, QtCore.Qt.Key.Key_Backspace)
        assert editor.toPlainText() == "Hell"
        simulate_keypress(
            editor,
            QtCore.Qt.Key.Key_Z,
            modifiers=QtCore.Qt.KeyboardModifier.ControlModifier,
        )
        assert editor.toPlainText() == "Hello"

    def test_undo_and_redo_rebuild_the_tree(self, editor):
        editor.setPlainText("x = 1")
        set_cursor_position(editor, 5)
        editor.insert_text("\ndef f():\n    pass")
        editor.undo()
        assert editor.toPlainText() == "x = 1"
        assert_tree_matches_fresh_parse(editor)
        editor.redo()
        assert editor.toPlainText() == "x = 1\ndef f():\n    pass"
        assert_tree_matches_fresh_parse(editor)

    def test_set_plain_text_without_undo_rebuilds_the_tree(self, editor):
        # Qt's edits must still be noticed with undo off
        editor.setUndoRedoEnabled(False)
        editor.setPlainText("x = 1")
        editor.appendPlainText("y = 2")
        assert_tree_matches_fresh_parse(editor)


class TestDocumentState:
    def test_document_cant_be_replaced(self, editor):
        doc = editor.document()
        with pytest.raises(NotImplementedError):
            editor.setDocument(QtGui.QTextDocument())
        assert editor.document() is doc

    def test_set_plain_text(self, editor):
        editor.setPlainText("Test content")
        assert editor.toPlainText() == "Test content"

    def test_clear_document(self, editor):
        """Clearing the document also clears the tree and the extra cursors"""
        editor.setPlainText("def foo():\n    pass")
        editor.cursors.replace_all([CursorState(0, 0), CursorState(5, 5)])
        editor.clear()
        assert editor.toPlainText() == ""
        assert editor.cursors.secondary == []
        assert_tree_matches_fresh_parse(editor)

    def test_document_line_count(self, editor):
        editor.setPlainText("Line 1\nLine 2\nLine 3")
        assert editor.document().blockCount() == 3

    def test_cursor_state_dataclass(self):
        state = CursorState(0, 5)
        assert state.anchor == 0
        assert state.position == 5
        assert state.hasSelection() is True
        assert state.selectionStart() == 0
        assert state.selectionEnd() == 5

    def test_cursor_state_no_selection(self):
        state = CursorState(5, 5)
        assert state.hasSelection() is False
        assert state.selectionStart() == 5
        assert state.selectionEnd() == 5


class TestEscapeKey:
    def test_escape_exits_multi_cursor(self, editor_with_multicursor):
        editor = editor_with_multicursor
        assert len(editor.cursors.secondary) == 2
        simulate_keypress(editor, QtCore.Qt.Key.Key_Escape)
        assert len(editor.cursors.secondary) == 0

    def test_escape_goes_on_without_secondary_cursors(self, editor):
        editor.setPlainText("ab")
        event = QtGui.QKeyEvent(
            QtCore.QEvent.Type.KeyPress,
            QtCore.Qt.Key.Key_Escape,
            QtCore.Qt.KeyboardModifier.NoModifier,
        )
        # Not handled, so a parent like a dialog can close on it
        assert editor.keys.handle_key_press(event) is False
        editor.cursors.replace_all([CursorState(0, 0), CursorState(1, 1)])
        assert editor.keys.handle_key_press(event) is True
        assert editor.cursors.secondary == []


KEY = QtCore.Qt.Key
MOD = QtCore.Qt.KeyboardModifier


@pytest.mark.usefixtures("clipboard")
class TestEditsOutsideTheKeyHandlers:
    """Every way of editing the text types at every cursor, and keeps the tree"""

    def two_cursors(self, editor):
        editor.setPlainText("a\nb")
        editor.cursors.replace_all([CursorState(1, 1), CursorState(3, 3)])

    def test_numpad_digit(self, editor):
        self.two_cursors(editor)
        simulate_keypress(editor, KEY.Key_1, "1", MOD.KeypadModifier)
        assert editor.toPlainText() == "a1\nb1"
        assert_tree_matches_fresh_parse(editor)

    def test_altgr_character(self, editor):
        self.two_cursors(editor)
        altgr = MOD.ControlModifier | MOD.AltModifier
        simulate_keypress(editor, KEY.Key_Q, "@", altgr)
        assert editor.toPlainText() == "a@\nb@"
        assert_tree_matches_fresh_parse(editor)

    def test_ctrl_letter_is_not_typed(self, editor):
        editor.setPlainText("a")
        simulate_keypress(editor, KEY.Key_Q, "\x11", MOD.ControlModifier)
        assert editor.toPlainText() == "a"

    def test_numpad_enter(self, editor):
        self.two_cursors(editor)
        simulate_keypress(editor, KEY.Key_Enter, "\r", MOD.KeypadModifier)
        assert editor.toPlainText() == "a\n\nb\n"
        assert_tree_matches_fresh_parse(editor)

    def test_insert_plain_text(self, editor):
        self.two_cursors(editor)
        editor.insertPlainText("x = 1")
        assert editor.toPlainText() == "ax = 1\nbx = 1"
        assert_tree_matches_fresh_parse(editor)

    def test_append_plain_text(self, editor):
        editor.setPlainText("x = 1")
        editor.appendPlainText("y = 2")
        assert editor.toPlainText() == "x = 1\ny = 2"
        assert_tree_matches_fresh_parse(editor)

    def test_append_html(self, editor):
        editor.setPlainText("x = 1")
        editor.cursors.replace_all([CursorState(0, 0), CursorState(5, 5)])
        editor.appendHtml("<b>y = 2</b>")
        assert editor.toPlainText() == "x = 1\ny = 2"
        assert editor.cursors.secondary == []
        assert_tree_matches_fresh_parse(editor)

    def test_qt_edit_before_an_error_still_resyncs(self, editor):
        """An untracked edit followed by an exception rebuilds the tree anyway"""
        self.two_cursors(editor)
        with pytest.raises(RuntimeError), editor._qt_edits():
            QtGui.QTextCursor(editor.document()).insertText("x = 1\n")
            raise RuntimeError
        assert editor.toPlainText() == "x = 1\na\nb"
        assert editor.cursors.secondary == []
        assert_tree_matches_fresh_parse(editor)

    def test_context_menu_cuts_every_cursor(self, editor):
        editor.setPlainText("ab\nab")
        editor.cursors.replace_all([CursorState(0, 1), CursorState(3, 4)])
        menu = editor.create_context_menu()
        actions = menu_actions(menu)
        assert not actions["&Undo"].isEnabled()
        actions["Cu&t"].trigger()
        assert editor.toPlainText() == "b\nb"
        assert_tree_matches_fresh_parse(editor)

    def test_context_menu_shows_shortcuts(self, editor):
        undo = menu_actions(editor.create_context_menu())["&Undo"]
        native = QtGui.QKeySequence("Ctrl+Z").toString(
            QtGui.QKeySequence.SequenceFormat.NativeText
        )
        assert undo.text() == f"&Undo\t{native}"
        # The shortcut is only shown, so it can't clash with the editor's
        assert undo.shortcut().isEmpty()

    def test_context_menu_adds_next_occurrence(self, editor):
        editor.setPlainText("ab ab")
        set_cursor_selection(editor, 0, 2)
        actions = menu_actions(editor.create_context_menu())
        assert not actions["Multi-Cursor/Clear Extra Cursors"].isEnabled()
        actions["Multi-Cursor/Add Next Occurrence"].trigger()
        assert len(editor.cursors.secondary) == 1

        actions = menu_actions(editor.create_context_menu())
        actions["Multi-Cursor/Clear Extra Cursors"].trigger()
        assert editor.cursors.secondary == []

    def test_line_ends_needs_a_selection(self, editor):
        editor.setPlainText("ab\nab")
        set_cursor_position(editor, 0)
        actions = menu_actions(editor.create_context_menu())
        assert not actions["Multi-Cursor/Cursors to Line Ends"].isEnabled()

    def test_context_menu_has_behavior_actions(self, editor):
        assert "Toggle Comment" in menu_actions(editor.create_context_menu())
        editor.remove_behavior(CommentToggle)
        assert "Toggle Comment" not in menu_actions(editor.create_context_menu())

    def test_context_menu_has_no_stray_separators(self, editor):
        for bh in list(editor._behaviors):
            editor.remove_behavior(type(bh))
        actions = editor.create_context_menu().actions()
        assert not actions[0].isSeparator()
        assert not actions[-1].isSeparator()
        assert not any(
            a.isSeparator() and b.isSeparator() for a, b in itertools.pairwise(actions)
        )

    def test_right_click_opens_the_context_menu(self, editor, monkeypatch):
        # QMenu.exec_ doesn't exist on PyQt6, so this runs the event handler
        shown = []

        class RecordingMenu(QtWidgets.QMenu):
            def exec(self, pos):
                shown.append(pos)

        menu_positions = []

        def create_context_menu(menu_pos=None):
            menu_positions.append(menu_pos)
            return RecordingMenu()

        monkeypatch.setattr(editor, "create_context_menu", create_context_menu)
        pos = QtCore.QPoint(5, 5)
        event = QtGui.QContextMenuEvent(
            QtGui.QContextMenuEvent.Reason.Mouse, pos, editor.mapToGlobal(pos)
        )
        editor.contextMenuEvent(event)
        assert shown == [editor.mapToGlobal(pos)]
        assert menu_positions == [pos]

    def test_input_method_text_rebuilds_the_tree(self, editor):
        self.two_cursors(editor)
        # Qt types input method text with its own cursor, at the primary only
        event = QtGui.QInputMethodEvent()
        event.setCommitString("é")
        editor.inputMethodEvent(event)
        assert editor.toPlainText() == "aé\nb"
        assert editor.cursors.secondary == []
        assert_tree_matches_fresh_parse(editor)


class TestExtraSelections:
    def test_selections_are_copied(self, bare_editor):
        given = [QtWidgets.QTextEdit.ExtraSelection()]
        bare_editor.set_selections("test", given)
        given.append(QtWidgets.QTextEdit.ExtraSelection())
        assert len(bare_editor.selections("test")) == 1
        bare_editor.selections("test").clear()
        assert len(bare_editor.selections("test")) == 1
