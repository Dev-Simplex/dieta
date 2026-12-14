-- Dieta — grupos de substituição iniciais (plano, seção 9, item 3).
-- Dado de referência estável (slugs fixos): vive em migration, não em semente solta.
-- reference_macro é o macro que a troca preserva (plano, seção 6.4).

INSERT INTO food_groups (slug, name, reference_macro, position) VALUES
  ('cereais-tuberculos', 'Cereais e tubérculos',        'carb',    10),
  ('leguminosas',        'Leguminosas',                 'carb',    20),
  ('frutas',             'Frutas',                      'carb',    30),
  ('vegetais',           'Verduras e legumes',          'carb',    40),
  ('proteinas-magras',   'Proteínas magras',            'protein', 50),
  ('proteinas-gordas',   'Proteínas gordas',            'protein', 60),
  ('laticinios',         'Laticínios',                  'protein', 70),
  ('gorduras',           'Gorduras e oleaginosas',      'fat',     80),
  ('suplementos',        'Suplementos (whey, isolado)', 'protein', 90),
  ('acucares-doces',     'Açúcares e doces',            'carb',   100)
ON CONFLICT (slug) DO NOTHING;
