import pandas as pd
import streamlit as st
import db

db.init_db()
st.title("Expense Tracker")

with st.form("add", clear_on_submit=True):
    date = st.date_input("Date")
    category = st.selectbox("Category", ["Food", "Travel", "Books", "Fun", "Other"])
    amount = st.number_input("Amount (₹)", min_value=0.0, step=10.0)
    note = st.text_input("Note")
    if st.form_submit_button("Add"):
        if amount > 0:
            db.add_expense(str(date), category, amount, note)
            st.success("Added")
        else:
            st.error("Enter an amount above 0")

df = pd.DataFrame(db.get_expenses(), columns=["ID", "Date", "Category", "Amount", "Note"])

if df.empty:
    st.info("No expenses yet")
else:
    st.metric("Total spent", f"₹{df['Amount'].sum():,.2f}")
    st.bar_chart(df.groupby("Category")["Amount"].sum())
    st.dataframe(df, hide_index=True)

    expense_id = st.selectbox("ID to delete", df["ID"].tolist())
    if st.button("Delete"):
        db.delete_expense(int(expense_id))
        st.rerun()