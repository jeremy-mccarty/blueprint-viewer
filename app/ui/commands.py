from PySide6.QtGui import QUndoCommand


class MoveCommand(QUndoCommand):
    """One drag = one command. moves: [(item, old_pos, new_pos)]; item.setPos keeps wires attached."""

    def __init__(self, moves):
        super().__init__(f"Move {len(moves)} node{'s' if len(moves) != 1 else ''}")
        self.moves = moves
        self._first = True

    def redo(self):
        if self._first:  # the drag already placed them
            self._first = False
            return
        for item, _old, new in self.moves:
            item.setPos(new)

    def undo(self):
        for item, old, _new in self.moves:
            item.setPos(old)


class DeleteCommand(QUndoCommand):
    """Remove node/comment items (and their wires) from scene and model; undo restores both."""

    def __init__(self, window, items):
        super().__init__(f"Delete {len(items)} node{'s' if len(items) != 1 else ''}")
        self.window, self.items = window, items
        self.wires = []
        self.index = {}

    def redo(self):
        scene, graph = self.window.scene, self.window.graph
        self.wires = []
        for item in self.items:
            for pi in getattr(item, "pin_items", {}).values():
                for wire in pi.wires:
                    if wire.scene() is scene:
                        scene.removeItem(wire)
                        self.wires.append(wire)
            scene.removeItem(item)
            if graph and item.node in graph.nodes:
                self.index[id(item)] = graph.nodes.index(item.node)
                graph.nodes.remove(item.node)
        self.window.after_edit()

    def undo(self):
        scene, graph = self.window.scene, self.window.graph
        for item in reversed(self.items):
            scene.addItem(item)
            if graph:
                graph.nodes.insert(self.index.get(id(item), len(graph.nodes)), item.node)
        for wire in self.wires:
            scene.addItem(wire)
            wire.update_path()
        self.window.after_edit()


class FormatCommand(QUndoCommand):
    """Auto-layout as ONE undo step. moves: [(item, old, new)]; comments: [(item, old_rect, new_rect)]."""

    def __init__(self, moves, comments, text="Format nodes"):
        super().__init__(text)
        self.moves, self.comments = moves, comments
        self._first = True

    def redo(self):
        if self._first:  # already applied (possibly animated) by the caller
            self._first = False
            return
        for item, _old, new in self.moves:
            item.setPos(new)
        for item, _old, new in self.comments:
            item.set_rect(*new)

    def undo(self):
        for item, old, _new in self.moves:
            item.setPos(old)
        for item, old, _new in self.comments:
            item.set_rect(*old)
