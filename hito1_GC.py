# CREDENTIALS
NEO4J_URI = "neo4j+s://0381c6f6.databases.neo4j.io"
NEO4J_USERNAME = "neo4j"
NEO4J_PASSWORD = "pMdiMaYkWEcg5Hr3G8VghVN4C8gvpOhEaLtdIXgs7XY"

# FILE PATH
EXCEL_PATH = 'COMBUSTIBLE_ENERO_V2.xls'

#terminal

#!pip install neo4j
import pandas as pd
from neo4j import GraphDatabase

class FuelGraphCreator:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def create_constraints(self):
        with self.driver.session() as session:
            constraints = [
                "CREATE CONSTRAINT IF NOT EXISTS FOR (v:Vehiculo) REQUIRE v.placa IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Estacion) REQUIRE e.nombre IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Area) REQUIRE a.nombre IS UNIQUE",
                "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Personal) REQUIRE p.id IS UNIQUE"
            ]

            for constraint in constraints:
                try:
                    session.run(constraint)
                    print(f"Constraint creado: {constraint}")
                except Exception as e:
                    print(f"Error al crear constraint: {e}")

    def create_indexes(self):
        with self.driver.session() as session:
            indexes = [
                "CREATE INDEX IF NOT EXISTS FOR (v:Vehiculo) ON (v.empresa)",
                "CREATE INDEX IF NOT EXISTS FOR ()-[r:ABASTECIO_EN]-() ON (r.fecha)",
                "CREATE INDEX IF NOT EXISTS FOR ()-[r:ABASTECIO_EN]-() ON (r.año)"
            ]

            for index in indexes:
                try:
                    session.run(index)
                    print(f"Índice creado: {index}")
                except Exception as e:
                    print(f"Error al crear índice: {e}")

    def load_data_from_excel(self, excel_path):
        df = pd.read_excel(excel_path)

        print(f"Columnas en el archivo: {list(df.columns)}")
        print(f"Total de registros a procesar: {len(df)}")

        required_columns = ['PLACA', 'ESTACION_SERVICIO', 'AREA_USO', 'PERSONAL_ABAST']
        missing_cols = [col for col in required_columns if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Columnas faltantes: {missing_cols}")

        batch_size = 500
        total_batches = (len(df) + batch_size - 1) // batch_size

        with self.driver.session() as session:
            for i in range(0, len(df), batch_size):
                batch = df.iloc[i:i+batch_size]
                batch_num = i // batch_size + 1

                print(f"Procesando lote {batch_num}/{total_batches}...")

                records = batch.to_dict('records')

                for record in records:
                    for key, value in record.items():
                        if pd.isna(value):
                            record[key] = None

                session.execute_write(self._create_graph_batch, records)

        print("Carga de datos completada!")

    def _create_graph_batch(self, tx, records):
        query = """
        UNWIND $records AS record

        // Solo crear si hay al menos PLACA o ESTACION_SERVICIO
        WITH record WHERE record.PLACA IS NOT NULL AND record.ESTACION_SERVICIO IS NOT NULL

        // Crear o encontrar Vehículo
        MERGE (v:Vehiculo {placa: record.PLACA})
        ON CREATE SET
            v.empresa = record.EMPRESA,
            v.num_documento = record.NUM_DOCUMENTO

        // Crear o encontrar Estación
        MERGE (e:Estacion {nombre: record.ESTACION_SERVICIO})
        ON CREATE SET
            e.ubigeo = record.UBIGEO,
            e.distrito = record.DISTRITO,
            e.provincia = record.PROVINCIA,
            e.departamento = record.DEPARTAMENTO,
            e.pais = record.PAIS

        // Crear o encontrar Área
        MERGE (a:Area {nombre: record.AREA_USO})

        // Crear o encontrar Personal
        MERGE (p:Personal {id: record.PERSONAL_ABAST})

        // Crear relación de pertenencia (Vehículo a Área)
        MERGE (v)-[:PERTENECE_A]->(a)

        // Crear relación de abastecimiento
        CREATE (v)-[r:ABASTECIO_EN]->(e)
        SET r.fecha = record.FEC_SALIDA,
            r.kilometraje = record.KILOMETRAJE,
            r.cantidad_galones = record.CANTIDAD_GALONES,
            r.precio_unitario = record.PRECIO_UNIT,
            r.importe_total = record.IMP_TOTAL_IGV,
            r.tipo_combustible = record.TIPO_COMBUSTIBLE,
            r.tipo_accion = record.TIPO_ACCION,
            r.año = record.F_AÑO,
            r.mes = record.MES,
            r.num_voucher = record.NUM_DOCUMENTO,
            r.personal_id = record.PERSONAL_ABAST
        """

        tx.run(query, records=records)

    def get_statistics(self):
        with self.driver.session() as session:
            stats = {
                'vehiculos': session.run("MATCH (v:Vehiculo) RETURN count(v) as count").single()['count'],
                'estaciones': session.run("MATCH (e:Estacion) RETURN count(e) as count").single()['count'],
                'areas': session.run("MATCH (a:Area) RETURN count(a) as count").single()['count'],
                'personal': session.run("MATCH (p:Personal) RETURN count(p) as count").single()['count'],
                'abastecimientos': session.run("MATCH ()-[r:ABASTECIO_EN]->() RETURN count(r) as count").single()['count']
            }

            print("\n=== Estadísticas del Grafo ===")
            for key, value in stats.items():
                print(f"{key.capitalize()}: {value}")

            return stats
        