from flask import Flask, render_template, request, redirect, session, flash
import mysql.connector

app = Flask(__name__)
app.secret_key = "secret123"

# ================= DATABASE =================
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Local123",
    database="fleamart"
)
cursor = db.cursor(dictionary=True)

# ================= HOME =================
@app.route('/')
def home():
    return render_template("home.html")

@app.route('/about')
def about():
    return render_template("about.html")


# ================= OWNER LOGIN =================
@app.route('/owner_login', methods=['GET', 'POST'])
def owner_login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        cursor.execute("SELECT * FROM owners WHERE email=%s AND password=%s",(email,password))
        owner = cursor.fetchone()

        if owner:
            session['owner'] = owner['id']
            return redirect('/owner')
        else:
            flash("Wrong login")

    return render_template("owner_login.html")


# ================= OWNER DASHBOARD =================
@app.route('/owner')
def owner():
    if 'owner' not in session:
        return redirect('/owner_login')
    return render_template("owner_dashboard.html")


# ================= LOGOUT =================
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


# ================= ADD EVENT =================
@app.route('/add_event', methods=['GET','POST'])
def add_event():
    if 'owner' not in session:
        return redirect('/owner_login')

    if request.method == 'POST':
        name = request.form['name']
        location = request.form['location']
        date = request.form['date']

        cursor.execute(
            "INSERT INTO events(name,location,date) VALUES(%s,%s,%s)",
            (name,location,date)
        )
        db.commit()
        flash("Event added")
        return redirect('/owner')

    return render_template("add_event.html")


# ================= ADD STALL =================
@app.route('/add_stall', methods=['GET','POST'])
def add_stall():
    if 'owner' not in session:
        return redirect('/owner_login')

    cursor.execute("SELECT * FROM events")
    events = cursor.fetchall()

    if request.method == 'POST':
        event_id = request.form['event']
        stall_no = request.form['stall']
        price = request.form['price']

        cursor.execute("""
            INSERT INTO stalls(event_id,stall_no,price,status)
            VALUES(%s,%s,%s,'available')
        """,(event_id,stall_no,price))
        db.commit()

        flash("Stall added")
        return redirect('/owner')

    return render_template("add_stall.html", events=events)


# ================= SELLER PANEL =================
@app.route('/events', methods=['GET','POST'])
def events():

    cursor.execute("SELECT id,name FROM sellers")
    sellers = cursor.fetchall()

    if request.method == 'POST':

        new_name = request.form.get('new_name')
        new_phone = request.form.get('new_phone')

        # NEW SELLER
        if new_name and new_phone:
            cursor.execute(
                "INSERT INTO sellers(name,phone) VALUES(%s,%s)",
                (new_name,new_phone)
            )
            db.commit()
            seller_id = cursor.lastrowid

        # EXISTING SELLER
        else:
            seller_id = request.form.get('seller_id')

        session['seller_id'] = seller_id

        # SHOW EVENTS LIST
        cursor.execute("SELECT * FROM events")
        events = cursor.fetchall()
        return render_template("select_event.html", events=events)

    return render_template("events.html", sellers=sellers)


# ================= VIEW STALLS =================
@app.route('/stalls/<int:event_id>')
def view_stalls(event_id):

    cursor.execute("SELECT * FROM events WHERE id=%s",(event_id,))
    event = cursor.fetchone()

    cursor.execute("SELECT * FROM stalls WHERE event_id=%s ORDER BY stall_no",(event_id,))
    stalls = cursor.fetchall()

    return render_template("stalls.html", stalls=stalls, event=event)


# ================= BOOK STALL =================
@app.route('/book/<int:stall_id>')
def book_stall(stall_id):

    if 'seller_id' not in session:
        return redirect('/events')

    seller_id = session['seller_id']

    cursor.execute("SELECT * FROM stalls WHERE id=%s",(stall_id,))
    stall = cursor.fetchone()

    if stall['status'] != 'available':
        flash("Already booked")
        return redirect(f"/stalls/{stall['event_id']}")

    # CREATE BOOKING
    cursor.execute(
        "INSERT INTO bookings(seller_id,stall_id) VALUES(%s,%s)",
        (seller_id,stall_id)
    )
    db.commit()
    booking_id = cursor.lastrowid

    return redirect(f"/payment/{booking_id}")


# ================= PAYMENT =================
@app.route('/payment/<int:booking_id>', methods=['GET','POST'])
def payment(booking_id):

    cursor.execute("""
        SELECT bookings.id, stalls.price, stalls.id as stall_id, stalls.event_id
        FROM bookings
        JOIN stalls ON bookings.stall_id = stalls.id
        WHERE bookings.id=%s
    """,(booking_id,))
    data = cursor.fetchone()

    if not data:
        flash("Booking not found")
        return redirect('/events')

    if request.method == 'POST':
        method = request.form.get('method').lower()   # IMPORTANT

        cursor.execute("""
            INSERT INTO payments(booking_id,amount,payment_method)
            VALUES(%s,%s,%s)
        """,(booking_id,data['price'],method))
        db.commit()

        cursor.execute(
            "UPDATE stalls SET status='booked' WHERE id=%s",
            (data['stall_id'],)
        )
        db.commit()

        flash("Payment successful & stall booked!")
        return redirect('/my_booking')

    return render_template("payment.html", data=data)



# ================= MY BOOKING =================
@app.route('/my_booking')
def my_booking():

    cursor.execute("""
        SELECT bookings.id, sellers.name, stalls.id as stall_id,
               stalls.stall_no, events.name as event_name, stalls.price
        FROM bookings
        JOIN sellers ON bookings.seller_id = sellers.id
        JOIN stalls ON bookings.stall_id = stalls.id
        JOIN events ON stalls.event_id = events.id
    """)
    bookings = cursor.fetchall()

    return render_template("my_booking.html", bookings=bookings)


# ================= CANCEL =================
@app.route('/cancel/<int:booking_id>/<int:stall_id>')
def cancel(booking_id, stall_id):

    cursor.execute("DELETE FROM payments WHERE booking_id=%s",(booking_id,))
    cursor.execute("DELETE FROM bookings WHERE id=%s",(booking_id,))
    cursor.execute("UPDATE stalls SET status='available' WHERE id=%s",(stall_id,))
    db.commit()

    flash("Cancelled")
    return redirect('/my_booking')


# ================= OWNER ALL BOOKINGS =================
@app.route('/all_bookings')
def all_bookings():

    cursor.execute("""
        SELECT bookings.id, sellers.name, sellers.phone,
               stalls.stall_no, events.name as event_name,
               stalls.price
        FROM bookings
        JOIN sellers ON bookings.seller_id = sellers.id
        JOIN stalls ON bookings.stall_id = stalls.id
        JOIN events ON stalls.event_id = events.id
    """)
    bookings = cursor.fetchall()

    return render_template("all_bookings.html", bookings=bookings)


# ================= RUN =================
if __name__ == "__main__":
    app.run(debug=True)
