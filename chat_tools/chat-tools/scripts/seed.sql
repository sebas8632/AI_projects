CREATE TABLE transactions (
  id          SERIAL PRIMARY KEY,
  occurred_on DATE NOT NULL,
  description TEXT NOT NULL,
  category    TEXT NOT NULL CHECK (category IN ('comida','transporte','servicios','ocio','salud')),
  amount_cop  NUMERIC(14,2) NOT NULL CHECK (amount_cop > 0)
);

INSERT INTO transactions (occurred_on, description, category, amount_cop) VALUES
('2026-11-02', 'Mercado',       'comida',     185000),
('2026-11-05', 'Uber',          'transporte',  23500),
('2026-11-10', 'Restaurante',   'comida',      96000),
('2026-11-15', 'Internet',      'servicios',  110000),
('2026-11-20', 'Cine',          'ocio',        42000),
('2026-12-01', 'Mercado',       'comida',     210000);
