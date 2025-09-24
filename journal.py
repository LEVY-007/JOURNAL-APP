#!/usr/bin/env python3
"""
Simple Goal & Journal desktop app (single-file)
- Uses Tkinter for GUI (standard library)
- Uses sqlite3 for persistence (creates journal.db in the same folder)

Features:
- Add Goals / Targets / To-Do items
- Mark items done/undone
- Edit / Delete items
- Journal entries (daily notes)
- Filters (by type and done state)
- Export items or journal to CSV

Run:
    python goal_journal_app.py

No external dependencies.
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sqlite3
import datetime
import csv
import os

DB_FILENAME = "journal.db"

# -------------------- Database layer --------------------
class DB:
    def __init__(self, filename=DB_FILENAME):
        self.conn = sqlite3.connect(filename)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY,
                type TEXT NOT NULL,
                title TEXT NOT NULL,
                notes TEXT,
                due_date TEXT,
                done INTEGER DEFAULT 0,
                created_at TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS journal (
                id INTEGER PRIMARY KEY,
                date TEXT NOT NULL,
                content TEXT
            )
            """
        )
        self.conn.commit()

    # Items
    def add_item(self, type_, title, notes=None, due_date=None):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO items (type, title, notes, due_date, done, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (type_, title, notes, due_date, datetime.datetime.now().isoformat()),
        )
        self.conn.commit()
        return cur.lastrowid

    def update_item(self, item_id, **fields):
        if not fields:
            return
        keys = []
        vals = []
        for k, v in fields.items():
            keys.append(f"{k} = ?")
            vals.append(v)
        vals.append(item_id)
        sql = f"UPDATE items SET {', '.join(keys)} WHERE id = ?"
        self.conn.execute(sql, vals)
        self.conn.commit()

    def delete_item(self, item_id):
        self.conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        self.conn.commit()

    def get_items(self, type_=None, done=None):
        sql = "SELECT * FROM items"
        params = []
        clauses = []
        if type_:
            clauses.append("type = ?")
            params.append(type_)
        if done is not None:
            clauses.append("done = ?")
            params.append(1 if done else 0)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY due_date IS NULL, due_date, created_at"
        cur = self.conn.execute(sql, params)
        return cur.fetchall()

    # Journal
    def add_journal(self, date_str, content):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO journal (date, content) VALUES (?, ?)", (date_str, content))
        self.conn.commit()
        return cur.lastrowid

    def update_journal(self, j_id, content):
        self.conn.execute("UPDATE journal SET content = ? WHERE id = ?", (content, j_id))
        self.conn.commit()

    def delete_journal(self, j_id):
        self.conn.execute("DELETE FROM journal WHERE id = ?", (j_id,))
        self.conn.commit()

    def get_journal_by_date(self, date_str):
        cur = self.conn.execute("SELECT * FROM journal WHERE date = ?", (date_str,))
        return cur.fetchone()

    def list_journal(self, limit=200):
        cur = self.conn.execute("SELECT * FROM journal ORDER BY date DESC LIMIT ?", (limit,))
        return cur.fetchall()

# -------------------- GUI / App --------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Journal")
        self.geometry("980x620")
        self.minsize(900, 520)
        self.db = DB()
        self.selected_type = tk.StringVar(value="todo")
        self.filter_done = tk.StringVar(value="all")
        self._build_ui()
        self.refresh_items()
        self.refresh_journal_list()

    def _build_ui(self):
        # Top controls
        top = ttk.Frame(self)
        top.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)

        ttk.Label(top, text="Add new:").pack(side=tk.LEFT)
    
        ttk.Button(top, text="To-Do", command=lambda: self.open_add_dialog('todo')).pack(side=tk.LEFT, padx=4)

        ttk.Label(top, text="   View:").pack(side=tk.LEFT, padx=(20,0))
        
        ttk.Radiobutton(top, text="To-Do", variable=self.selected_type, value="todo", command=self.refresh_items).pack(side=tk.LEFT)

        ttk.Label(top, text="   Done:").pack(side=tk.LEFT, padx=(20,0))
        ttk.Combobox(top, textvariable=self.filter_done, values=["done","not done"], width=10).pack(side=tk.LEFT)
   

        # Main pane
        main = ttk.Frame(self)
        main.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)

        # Left: items list
        left = ttk.Frame(main)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(left, columns=("type","title","due","done"), show='headings', selectmode='browse')
        self.tree.heading('type', text='Type')
        self.tree.heading('title', text='Title')
        self.tree.heading('due', text='Due')
        self.tree.heading('done', text='Done')
        self.tree.column('type', width=80, anchor='center')
        self.tree.column('title', width=380)
        self.tree.column('due', width=120, anchor='center')
        self.tree.column('done', width=60, anchor='center')
        self.tree.pack(fill=tk.BOTH, expand=True, side=tk.TOP)
        self.tree.bind('<<TreeviewSelect>>', self.on_item_select)

        btns = ttk.Frame(left)
        btns.pack(fill=tk.X)
        ttk.Button(btns, text="Mark Done/Undone", command=self.toggle_done).pack(side=tk.LEFT, padx=4, pady=6)
        ttk.Button(btns, text="Edit", command=self.edit_selected).pack(side=tk.LEFT, padx=4)
        ttk.Button(btns, text="Delete", command=self.delete_selected).pack(side=tk.LEFT, padx=4)

        # Right: details / journal
        right = ttk.Notebook(main)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Item detail tab
        detail_frame = ttk.Frame(right)
        right.add(detail_frame, text="Item Detail")

        ttk.Label(detail_frame, text="Title:").pack(anchor='nw', padx=6, pady=(6,0))
        self.detail_title = tk.StringVar()
        ttk.Entry(detail_frame, textvariable=self.detail_title).pack(fill=tk.X, padx=6)

        ttk.Label(detail_frame, text="Notes:").pack(anchor='nw', padx=6, pady=(6,0))
        self.detail_notes = tk.Text(detail_frame, height=8)
        self.detail_notes.pack(fill=tk.BOTH, padx=6, pady=(0,6), expand=False)

        bottom_detail = ttk.Frame(detail_frame)
        bottom_detail.pack(fill=tk.X, padx=6, pady=6)
        ttk.Label(bottom_detail, text="Due (YYYY-MM-DD) :").pack(side=tk.LEFT)
        self.detail_due = tk.StringVar()
        ttk.Entry(bottom_detail, textvariable=self.detail_due, width=14).pack(side=tk.LEFT, padx=6)
        ttk.Button(bottom_detail, text="Save Changes", command=self.save_detail_changes).pack(side=tk.RIGHT)

        # Journal tab
        journal_frame = ttk.Frame(right)
        right.add(journal_frame, text="Journal")

        journal_top = ttk.Frame(journal_frame)
        journal_top.pack(fill=tk.X, padx=6, pady=6)
        ttk.Button(journal_top, text="New Entry Today", command=self.new_journal_today).pack(side=tk.LEFT)
        ttk.Button(journal_top, text="Save Entry", command=self.save_journal).pack(side=tk.LEFT, padx=8)
        ttk.Button(journal_top, text="Delete Entry", command=self.delete_journal).pack(side=tk.LEFT)
        ttk.Button(journal_top, text="Refresh List", command=self.refresh_journal_list).pack(side=tk.LEFT, padx=8)

        self.journal_date_var = tk.StringVar(value=datetime.date.today().isoformat())
        ttk.Label(journal_top, text="Date:").pack(side=tk.LEFT)
        ttk.Entry(journal_top, textvariable=self.journal_date_var, width=12).pack(side=tk.LEFT)

        self.journal_text = tk.Text(journal_frame)
        self.journal_text.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # Journal list
        journal_list_frame = ttk.Frame(journal_frame)
        journal_list_frame.pack(fill=tk.X, padx=6, pady=(0,6))
        ttk.Label(journal_list_frame, text="Recent entries:").pack(side=tk.LEFT)
        self.journal_listbox = tk.Listbox(journal_list_frame, height=6)
        self.journal_listbox.pack(fill=tk.X, expand=True, padx=6, pady=4)
        self.journal_listbox.bind('<<ListboxSelect>>', self.on_journal_select)

    # ---------------- UI actions ----------------
    def open_add_dialog(self, type_):
        dialog = AddItemDialog(self, type_)
        self.wait_window(dialog)
        if dialog.result:
            title, notes, due = dialog.result
            self.db.add_item(type_, title, notes, due)
            self.refresh_items()

    def refresh_items(self):
        for r in self.tree.get_children():
            self.tree.delete(r)
        type_v = self.selected_type.get()
        type_filter = None if type_v == 'all' else type_v
        fd = self.filter_done.get()
        if fd == 'all':
            done_filter = None
        elif fd == 'done':
            done_filter = True
        else:
            done_filter = False
        items = self.db.get_items(type_filter, done_filter)
        for it in items:
            due = it['due_date'] if it['due_date'] else ''
            done = '\u2713' if it['done'] else ''
            self.tree.insert('', 'end', iid=str(it['id']), values=(it['type'], it['title'], due, done))

    def on_item_select(self, _ev):
        sel = self.tree.selection()
        if not sel:
            return
        item_id = int(sel[0])
        cur = self.db.conn.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        row = cur.fetchone()
        if row:
            self.detail_title.set(row['title'])
            self.detail_notes.delete('1.0', tk.END)
            if row['notes']:
                self.detail_notes.insert(tk.END, row['notes'])
            self.detail_due.set(row['due_date'] or '')

    def toggle_done(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select","Please select an item first")
            return
        item_id = int(sel[0])
        cur = self.db.conn.execute("SELECT done FROM items WHERE id = ?", (item_id,))
        r = cur.fetchone()
        if not r:
            return
        new_done = 0 if r['done'] else 1
        self.db.update_item(item_id, done=new_done)
        self.refresh_items()

    def edit_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select","Please select an item first")
            return
        item_id = int(sel[0])
        cur = self.db.conn.execute("SELECT * FROM items WHERE id = ?", (item_id,))
        row = cur.fetchone()
        if not row:
            return
        dialog = EditItemDialog(self, row)
        self.wait_window(dialog)
        if dialog.result:
            title, notes, due = dialog.result
            self.db.update_item(item_id, title=title, notes=notes, due_date=due)
            self.refresh_items()

    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select","Please select an item first")
            return
        item_id = int(sel[0])
        if messagebox.askyesno("Confirm","Delete selected item permanently?"):
            self.db.delete_item(item_id)
            self.refresh_items()

    def save_detail_changes(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select","Please select an item first")
            return
        item_id = int(sel[0])
        title = self.detail_title.get().strip()
        notes = self.detail_notes.get('1.0', tk.END).strip()
        due = self.detail_due.get().strip() or None
        self.db.update_item(item_id, title=title, notes=notes, due_date=due)
        self.refresh_items()

    # ---------------- Journal ----------------
    def new_journal_today(self):
        self.journal_date_var.set(datetime.date.today().isoformat())
        self.journal_text.delete('1.0', tk.END)

    def save_journal(self):
        date_s = self.journal_date_var.get().strip()
        if not date_s:
            messagebox.showerror('Error','Please enter a date in YYYY-MM-DD')
            return
        try:
            datetime.date.fromisoformat(date_s)
        except Exception:
            messagebox.showerror('Error','Invalid date format. Use YYYY-MM-DD')
            return
        content = self.journal_text.get('1.0', tk.END).strip()
        existing = self.db.get_journal_by_date(date_s)
        if existing:
            self.db.update_journal(existing['id'], content)
        else:
            self.db.add_journal(date_s, content)
        messagebox.showinfo('Saved', 'Journal entry saved')
        self.refresh_journal_list()

    def delete_journal(self):
        sel = self.journal_listbox.curselection()
        if not sel:
            messagebox.showinfo('Select','Select a journal entry')
            return
        item = self.journal_listbox.get(sel[0])
        j_id = int(item.split('|')[0])
        if messagebox.askyesno('Confirm','Delete this journal entry?'):
            self.db.delete_journal(j_id)
            self.refresh_journal_list()
            self.journal_text.delete('1.0', tk.END)

    def refresh_journal_list(self):
        self.journal_listbox.delete(0, tk.END)
        rows = self.db.list_journal(200)
        for r in rows:
            preview = (r['content'] or '').strip().split('\n')[0][:60]
            self.journal_listbox.insert(tk.END, f"{r['id']}|{r['date']} - {preview}")

    def on_journal_select(self, _ev):
        sel = self.journal_listbox.curselection()
        if not sel:
            return
        item = self.journal_listbox.get(sel[0])
        j_id = int(item.split('|')[0])
        cur = self.db.conn.execute("SELECT * FROM journal WHERE id = ?", (j_id,))
        r = cur.fetchone()
        if r:
            self.journal_date_var.set(r['date'])
            self.journal_text.delete('1.0', tk.END)
            if r['content']:
                self.journal_text.insert(tk.END, r['content'])

 


# -------------------- Simple dialogs --------------------
class AddItemDialog(tk.Toplevel):
    def __init__(self, parent, type_):
        super().__init__(parent)
        self.title(f"Add new {type_.capitalize()}")
        self.result = None
        self.transient(parent)
        self.grab_set()
        ttk.Label(self, text=f"Add new {type_.capitalize()}").pack(padx=8, pady=8)
        ttk.Label(self, text="Title:").pack(anchor='w', padx=8)
        self.title_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.title_var, width=60).pack(padx=8, pady=4)
        ttk.Label(self, text="Notes (optional):").pack(anchor='w', padx=8)
        self.notes = tk.Text(self, height=6, width=60)
        self.notes.pack(padx=8, pady=4)
        ttk.Label(self, text="Due (YYYY-MM-DD) optional:").pack(anchor='w', padx=8)
        self.due_var = tk.StringVar()
        ttk.Entry(self, textvariable=self.due_var).pack(padx=8, pady=(0,8))
        btn = ttk.Frame(self)
        btn.pack(padx=8, pady=8)
        ttk.Button(btn, text="Add", command=self.on_add).pack(side=tk.LEFT)
        ttk.Button(btn, text="Cancel", command=self.destroy).pack(side=tk.LEFT, padx=8)

    def on_add(self):
        title = self.title_var.get().strip()
        if not title:
            messagebox.showerror('Error','Title is required')
            return
        notes = self.notes.get('1.0', tk.END).strip()
        due = self.due_var.get().strip() or None
        if due:
            try:
                datetime.date.fromisoformat(due)
            except Exception:
                messagebox.showerror('Error','Due date invalid. Use YYYY-MM-DD')
                return
        self.result = (title, notes, due)
        self.destroy()

class EditItemDialog(AddItemDialog):
    def __init__(self, parent, row):
        super().__init__(parent, row['type'])
        self.title(f"Edit {row['type'].capitalize()}")
        self.title_var.set(row['title'])
        if row['notes']:
            self.notes.delete('1.0', tk.END)
            self.notes.insert(tk.END, row['notes'])
        if row['due_date']:
            self.due_var.set(row['due_date'])

# -------------------- run --------------------
if __name__ == '__main__':
    # Ensure database file exists in same folder
    app = App()
    app.mainloop()
