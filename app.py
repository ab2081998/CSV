import io
import os
import zipfile
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Warmup CSV Splitter", layout="centered")
st.title("Email Warmup CSV Splitter")

# 1. File Upload UI (Upfront Email Count beside uploader)
upload_col, count_col = st.columns([3, 1], vertical_alignment="center")

with upload_col:
    uploaded_file = st.file_uploader("Apni Master CSV file upload karein", type=["csv"])

no_header_csv = st.checkbox(
    "Uploaded CSV mein koi header row nahi hai (pehli row hi email address hai)",
    value=False,
)

df = None
total_rows = 0
email_column_valid = False

if uploaded_file is not None:
    read_kwargs = {"header": None} if no_header_csv else {}
    raw_df = pd.read_csv(uploaded_file, **read_kwargs)

    # Normalize column names to ensure "email" is used consistently
    raw_df.columns = [str(col).strip().lower() for col in raw_df.columns]
    email_aliases = {"email", "e-mail", "e_mail", "email_address", "email address", "mail"}
    for col in raw_df.columns:
        if col in email_aliases:
            raw_df.rename(columns={col: "email"}, inplace=True)
            break

    if "email" not in raw_df.columns and len(raw_df.columns) == 1:
        raw_df.columns = ["email"]

    if "email" in raw_df.columns:
        df = raw_df[["email"]].dropna()
        df["email"] = df["email"].astype(str).str.strip()
        df = df[df["email"] != ""].reset_index(drop=True)
        total_rows = len(df)
        email_column_valid = True

with count_col:
    st.metric("Uploaded Emails", f"{total_rows:,}" if uploaded_file is not None else "—")

# 2. Schedule Mode Selection
st.subheader("Email Volume Schedule")

mode_label_col, need_badge_col = st.columns([2, 3], vertical_alignment="center")
with mode_label_col:
    mode = st.radio(
        "Schedule Mode chunein:",
        ["Auto Multiplier (Base × Increase per Day)", "Manual Day-by-Day Boxes (15 Days)"],
        horizontal=True,
    )

daily_volumes = []

if mode == "Auto Multiplier (Base × Increase per Day)":
    col1, col2, col3 = st.columns(3)
    with col1:
        base_emails = st.number_input("Base Emails (Day 1)", min_value=1, value=200, step=50)
    with col2:
        multiplier = st.number_input(
            "Daily Increase Multiplier", min_value=1.0, value=1.5, step=0.1, format="%.2f"
        )
    with col3:
        num_days = st.number_input("No. of Days Needed", min_value=1, max_value=60, value=15, step=1)

    current_vol = float(base_emails)
    for day in range(1, int(num_days) + 1):
        vol = round(current_vol)
        daily_volumes.append((day, vol))
        current_vol *= multiplier
else:
    default_volumes = [
        200, 400, 900, 1400, 2300, 3500, 5000, 7000, 9500, 12000, 15000, 20000, 25000, 30000, 35000,
    ]
    st.caption("Har din ke liye kitne emails chahiye wo niche boxes mein enter karein:")
    for row in range(3):
        cols = st.columns(5)
        for col_idx in range(5):
            day_num = row * 5 + col_idx + 1
            with cols[col_idx]:
                vol = st.number_input(
                    f"Day {day_num}",
                    min_value=0,
                    value=default_volumes[day_num - 1],
                    step=100,
                    key=f"day_{day_num}",
                )
                daily_volumes.append((day_num, vol))

total_needed_emails = sum(vol for _, vol in daily_volumes)

with need_badge_col:
    if mode == "Auto Multiplier (Base × Increase per Day)":
        st.markdown(
            f"**Master CSV mein need:** `{total_needed_emails:,}` emails "
            f"*(Base {base_emails:,} × {multiplier:.2f}x for {int(num_days)} days)*"
        )
    else:
        st.markdown(
            f"**Master CSV mein need:** `{total_needed_emails:,}` emails "
            f"*({len(daily_volumes)} days schedule)*"
        )

# Build schedule rows with cumulative count and availability status (List View)
schedule_rows = []
cumulative_needed = 0

for day_num, vol in daily_volumes:
    prev_cum = cumulative_needed
    cumulative_needed += vol

    if uploaded_file is None:
        status = "Pending Upload"
        available_for_day = vol
    elif not email_column_valid:
        status = "Invalid Email Column"
        available_for_day = 0
    elif prev_cum >= total_rows:
        status = "Data Exhausted (0 left)"
        available_for_day = 0
    elif cumulative_needed > total_rows:
        status = f"Partial ({total_rows - prev_cum:,}/{vol:,})"
        available_for_day = total_rows - prev_cum
    else:
        status = "Covered"
        available_for_day = vol

    schedule_rows.append(
        {
            "Day": f"Day {day_num}",
            "Emails Needed": vol,
            "Available / Allocated": available_for_day,
            "Cumulative Needed": cumulative_needed,
            "Status": status,
        }
    )

# Expander: Generated Day-by-Day Schedule (Before-Split Warning + List View)
with st.expander("Generated Day-by-Day Schedule Dekhein", expanded=True):
    if uploaded_file is not None and email_column_valid:
        if cumulative_needed > total_rows:
            shortfall_preview = cumulative_needed - total_rows
            st.warning(
                f"⚠️ **Before-Split Data Limit Warning:** Total needed emails (**{cumulative_needed:,}**) "
                f"uploaded emails (**{total_rows:,}**) se zyada hain. **{shortfall_preview:,}** emails kam padenge; "
                "jahan data khatam hoga wahan split ruk jayega."
            )
        elif total_rows > cumulative_needed:
            extra_preview = total_rows - cumulative_needed
            st.info(
                f"ℹ️ **Remaining Data Notice:** Schedule ke baad **{extra_preview:,}** extra emails bachenge, "
                "jo split hone par **`_Remaining.csv`** mein save honge."
            )

    st.dataframe(pd.DataFrame(schedule_rows), use_container_width=True, hide_index=True)

# 3. Process Uploaded CSV
if uploaded_file is not None:
    base_name = os.path.splitext(uploaded_file.name)[0]

    if not email_column_valid:
        st.error("Uploaded CSV mein 'email' column nahi mila.")
    else:
        required_sum = sum(vol for _, vol in daily_volumes)
        remaining_est = max(0, total_rows - required_sum)

        st.info(
            f"**Uploaded File:** `{uploaded_file.name}` | "
            f"**Total Rows:** `{total_rows:,}` | "
            f"**Total Needed ({len(daily_volumes)} Days):** `{required_sum:,}` | "
            f"**Estimated Remaining:** `{remaining_est:,}`"
        )

        if required_sum > total_rows:
            st.warning(
                f"⚠️ Total required emails ({required_sum:,}) file ki total rows ({total_rows:,}) se zyada hain. "
                "Jahan data khatam hoga, wahin alert milega aur split ruk jayega."
            )

        randomize = st.checkbox("Upload ke baad rows ko Randomize (Shuffle) karein", value=True)

        if st.button("Split CSV Files", type="primary"):
            if randomize:
                df = df.sample(frac=1, random_state=None).reset_index(drop=True)

            zip_buffer = io.BytesIO()
            start_idx = 0
            summary_data = []
            exhausted_at_day = None
            shortfall_emails = 0

            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                for day, volume in daily_volumes:
                    if volume <= 0:
                        continue

                    if start_idx >= total_rows:
                        if exhausted_at_day is None:
                            exhausted_at_day = day
                        shortfall_emails += volume
                        continue

                    end_idx = start_idx + volume
                    if end_idx > total_rows:
                        actual_taken = total_rows - start_idx
                        shortfall_emails += end_idx - total_rows
                        if exhausted_at_day is None:
                            exhausted_at_day = day
                        end_idx = total_rows
                    else:
                        actual_taken = volume

                    chunk = df.iloc[start_idx:end_idx]
                    out_filename = f"{base_name}_Day{day}.csv"
                    csv_bytes = chunk.to_csv(
                        columns=["email"], header=["email"], index=False
                    ).encode("utf-8")
                    zip_file.writestr(out_filename, csv_bytes)

                    summary_data.append(
                        {
                            "Day": f"Day {day}",
                            "File Name": out_filename,
                            "Email Count": len(chunk),
                            "Status": "Partial (Data khatam)" if actual_taken < volume else "Complete",
                        }
                    )
                    start_idx = end_idx

                # Exceeded / remaining emails after all scheduled days
                if start_idx < total_rows:
                    remaining = df.iloc[start_idx:]
                    rem_filename = f"{base_name}_Remaining.csv"
                    rem_bytes = remaining.to_csv(
                        columns=["email"], header=["email"], index=False
                    ).encode("utf-8")
                    zip_file.writestr(rem_filename, rem_bytes)
                    summary_data.append(
                        {
                            "Day": "Remaining",
                            "File Name": rem_filename,
                            "Email Count": len(remaining),
                            "Status": "Exceeded / Extra Emails",
                        }
                    )

            if exhausted_at_day is not None:
                st.warning(
                    f"⚠️ **Data Limit Alert:** Uploaded data **Day {exhausted_at_day}** par khatam ho gaya "
                    f"({start_idx:,} / {total_rows:,} emails use hue). Aage ke schedule mein **{shortfall_emails:,}** emails kam pad gaye."
                )

            if summary_data:
                st.success(f"Total {len(summary_data)} files taiyar hain!")
                st.dataframe(pd.DataFrame(summary_data), use_container_width=True, hide_index=True)
                st.download_button(
                    label="Download All Split CSVs (ZIP)",
                    data=zip_buffer.getvalue(),
                    file_name=f"{base_name}_split_files.zip",
                    mime="application/zip",
                )
            else:
                st.error("Koi file generate nahi hui. Kripya valid email count dalein.")
