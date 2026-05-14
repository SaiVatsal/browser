"""
april/favorites_bar.py — Bookmarks toolbar for April browser.
"""
from PyQt6.QtCore import Qt, QUrl, pyqtSignal, QMimeData
from PyQt6.QtGui import QAction, QDrag
from PyQt6.QtWidgets import (
    QToolBar, QToolButton, QMenu, QInputDialog,
    QMessageBox, QWidget, QHBoxLayout
)


class FavoriteItem:
    """Represents a single bookmark."""
    def __init__(self, title: str, url: str, icon: str = "⭐"):
        self.title = title
        self.url = url
        self.icon = icon


class FavoritesBar(QToolBar):
    """Bookmarks toolbar with drag-reorder and edit support."""

    favorite_clicked = pyqtSignal(QUrl)

    def __init__(self, encrypted_store=None, parent=None):
        super().__init__("Favorites", parent)
        self.setObjectName("favoritesBar")
        self.setMovable(False)
        self.setFloatable(False)
        self._store = encrypted_store
        self._favorites: list[FavoriteItem] = []
        self._load()

    def _load(self):
        if self._store:
            data = self._store.load("favorites", [])
            self._favorites = [
                FavoriteItem(f.get("title", ""), f.get("url", ""), f.get("icon", "⭐"))
                for f in data if isinstance(f, dict)
            ]
        self._rebuild_ui()

    def _save(self):
        if self._store:
            data = [
                {"title": f.title, "url": f.url, "icon": f.icon}
                for f in self._favorites
            ]
            self._store.save("favorites", data)

    def _rebuild_ui(self):
        self.clear()
        for i, fav in enumerate(self._favorites):
            btn = QToolButton()
            btn.setText(f"{fav.icon} {fav.title}")
            btn.setToolTip(fav.url)
            btn.setObjectName(f"fav_{i}")
            btn.clicked.connect(lambda checked, u=fav.url: self.favorite_clicked.emit(QUrl(u)))
            btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            btn.customContextMenuRequested.connect(lambda pos, idx=i, b=btn: self._ctx_menu(idx, b, pos))
            self.addWidget(btn)

    def add_favorite(self, title: str, url: str):
        # Avoid duplicates
        for f in self._favorites:
            if f.url == url:
                return
        self._favorites.append(FavoriteItem(title, url))
        self._save()
        self._rebuild_ui()

    def remove_favorite(self, index: int):
        if 0 <= index < len(self._favorites):
            self._favorites.pop(index)
            self._save()
            self._rebuild_ui()

    def _ctx_menu(self, index: int, btn: QToolButton, pos):
        menu = QMenu(self)
        edit_act = menu.addAction("✏️ Edit")
        delete_act = menu.addAction("🗑️ Delete")
        action = menu.exec(btn.mapToGlobal(pos))
        if action == edit_act:
            self._edit_favorite(index)
        elif action == delete_act:
            self.remove_favorite(index)

    def _edit_favorite(self, index: int):
        if 0 <= index < len(self._favorites):
            fav = self._favorites[index]
            title, ok = QInputDialog.getText(self, "Edit Favorite", "Title:", text=fav.title)
            if ok and title:
                url, ok2 = QInputDialog.getText(self, "Edit Favorite", "URL:", text=fav.url)
                if ok2 and url:
                    fav.title = title
                    fav.url = url
                    self._save()
                    self._rebuild_ui()

    @property
    def favorites(self):
        return self._favorites
