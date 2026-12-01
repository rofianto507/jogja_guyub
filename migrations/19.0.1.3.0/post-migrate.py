"""Istilah "sambang" menjadi "giat lapangan": sesuaikan nomor yang sudah tersimpan.

data/sequence.xml bersifat noupdate, jadi upgrade biasa tidak mengubahnya.
"""


def migrate(cr, version):
    cr.execute("""
        UPDATE ir_sequence s
           SET name = 'Nomor Giat Lapangan Guyub', prefix = 'GIAT/%(year)s/'
          FROM ir_model_data d
         WHERE d.module = 'jogja_guyub' AND d.name = 'seq_guyub_sambang'
           AND d.model = 'ir.sequence' AND d.res_id = s.id
    """)
    cr.execute("UPDATE guyub_sambang SET name = 'GIAT/' || substr(name, 5) WHERE name LIKE 'SBG/%'")
