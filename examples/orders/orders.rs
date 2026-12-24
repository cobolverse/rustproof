//! Prices the orders in `orders.csv` and prints a summary per product.

use std::fs;
use std::process::ExitCode;

type Cents = u64;

const LINE_WIDTH: usize = 60;
const UNITS_LIMIT: u32 = 100_000;
/// Sales totals have seven digits before the decimal point; higher ones are lost.
const SALES_LIMIT: Cents = 1_000_000_000;

struct Product {
    code: &'static str,
    name: &'static str,
    price: Cents,
}

const PRODUCTS: [Product; 4] = [
    Product { code: "BOLT", name: "HEX BOLT", price: 25 },
    Product { code: "GEAR", name: "GEAR 40T", price: 1250 },
    Product { code: "LAMP", name: "WORK LAMP", price: 3999 },
    Product { code: "VISE", name: "BENCH VISE", price: 12999 },
];

#[derive(Default, Clone, Copy)]
struct Sales {
    units: u32,
    value: Cents,
}

struct Order {
    customer: String,
    product: usize,
    quantity: u32,
    has_coupon: bool,
}

impl Order {
    /// Reads `customer,product,quantity[,coupon]`, or says why it can't be filled.
    fn parse(line: &str) -> Result<Order, String> {
        let fields = split_fields(line);
        let [customer, code, quantity, rest @ ..] = fields.as_slice() else {
            return Err("TOO FEW FIELDS".to_string());
        };
        let code = fixed(code, 6);
        let quantity_text = fixed(quantity, 6);
        let quantity = parse_quantity(&quantity_text)
            .ok_or_else(|| format!("BAD QUANTITY {}", first_word(&quantity_text)))?;
        let product = PRODUCTS
            .iter()
            .position(|p| p.code == code.trim_end())
            .ok_or_else(|| format!("NO PRODUCT {}", first_word(&code)))?;
        let coupon = rest.first().map_or(String::new(), |c| fixed(c, 8));
        Ok(Order {
            customer: fixed(customer, 15),
            product,
            quantity,
            has_coupon: coupon.trim_end() == "TENOFF",
        })
    }

    fn discount_percent(&self) -> u64 {
        let for_quantity = match self.quantity {
            0..=9 => 0,
            10..=99 => 5,
            _ => 12,
        };
        for_quantity + if self.has_coupon { 10 } else { 0 }
    }

    fn amount(&self) -> Cents {
        let full = u64::from(self.quantity) * PRODUCTS[self.product].price;
        (full * (100 - self.discount_percent()) + 50) / 100
    }
}

/// Up to four comma-separated fields. A comma in the last column ends the line.
fn split_fields(line: &str) -> Vec<&str> {
    let line = line.strip_suffix(',').unwrap_or(line);
    line.split(',').take(4).collect()
}

/// The text cut or padded to a field's width.
fn fixed(text: &str, width: usize) -> String {
    format!("{text:<width$.width$}")
}

fn first_word(text: &str) -> &str {
    text.split(' ').next().unwrap_or("")
}

/// One to four digits up to the first space, and not zero.
fn parse_quantity(text: &str) -> Option<u32> {
    let digits = first_word(text);
    if digits.len() > 4 || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    digits.parse().ok().filter(|&n| n > 0)
}

/// Dollars and cents with thousands separators, 12 columns wide.
fn money(amount: Cents) -> String {
    format!("{:>9}.{:02}", thousands(amount / 100), amount % 100)
}

fn thousands(n: u64) -> String {
    match (n / 1_000_000, n / 1000 % 1000, n % 1000) {
        (0, 0, units) => format!("{units}"),
        (0, thousands, units) => format!("{thousands},{units:03}"),
        (millions, thousands, units) => format!("{millions},{thousands:03},{units:03}"),
    }
}

/// Prints the priced order and adds it to the product's sales.
fn fill(order: &Order, sales: &mut Sales) {
    let product = &PRODUCTS[order.product];
    let amount = order.amount();
    if sales.units + order.quantity < UNITS_LIMIT {
        sales.units += order.quantity;
    } else {
        println!("UNITS OVERFLOW {:<6}", product.code);
    }
    sales.value = (sales.value + amount) % SALES_LIMIT;
    let customer = order.customer.split("  ").next().unwrap_or("");
    println!("{:<30}{}", format!("{customer} / {}", product.name), money(amount));
}

fn main() -> ExitCode {
    let Ok(file) = fs::read_to_string("orders.csv") else {
        eprintln!("cannot read orders.csv");
        return ExitCode::FAILURE;
    };
    let mut sales = [Sales::default(); PRODUCTS.len()];
    let mut any_rejected = false;

    for (index, line) in file.lines().enumerate() {
        let line = fixed(line, LINE_WIDTH).to_ascii_uppercase();
        if line.trim_end().is_empty() || line.starts_with('#') {
            continue;
        }
        match Order::parse(&line) {
            Ok(order) => fill(&order, &mut sales[order.product]),
            Err(problem) => {
                println!("LINE {:04}: {problem:<50}", index + 1);
                any_rejected = true;
            }
        }
    }

    for (product, sold) in PRODUCTS.iter().zip(&sales) {
        println!("{:<10}{:>6} {}", product.name, thousands(sold.units.into()), money(sold.value));
    }
    ExitCode::from(u8::from(any_rejected))
}
