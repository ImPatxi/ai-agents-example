CREATE TABLE jugadores (
  citizenid VARCHAR(8) PRIMARY KEY,
  nombre VARCHAR(50) NOT NULL,
  apellido VARCHAR(50) NOT NULL,
  trabajo VARCHAR(30) NOT NULL,
  banco INTEGER NOT NULL,
  efectivo INTEGER NOT NULL,
  ip VARCHAR(45),
  license VARCHAR(60),
  discord VARCHAR(40),
  creado DATE NOT NULL
);

CREATE TABLE movimientos_banco (
  id INTEGER PRIMARY KEY,
  citizenid VARCHAR(8) NOT NULL REFERENCES jugadores(citizenid),
  fecha DATETIME NOT NULL,
  tipo VARCHAR(15) NOT NULL,
  importe INTEGER NOT NULL,
  concepto VARCHAR(120) NOT NULL
);
CREATE INDEX idx_mov_cid_fecha ON movimientos_banco (citizenid, fecha);

CREATE TABLE vehiculos (
  matricula VARCHAR(8) PRIMARY KEY,
  citizenid VARCHAR(8) NOT NULL REFERENCES jugadores(citizenid),
  modelo VARCHAR(30) NOT NULL,
  en_garaje INTEGER NOT NULL,
  garaje VARCHAR(40) NOT NULL
);
CREATE INDEX idx_veh_cid ON vehiculos (citizenid);
