def calculate_total(lines, tax_rate=0.0):
    subtotal = sum(float(line['price']) for line in lines)
    return round(subtotal * (1 + tax_rate), 2)
