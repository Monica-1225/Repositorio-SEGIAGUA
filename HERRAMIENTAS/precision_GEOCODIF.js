/**
 * Obtiene el nivel de precisión (Location Type) de una dirección usando Google Maps.
 * @param {string} direccion La dirección a buscar.
 * @return {string} El tipo de ubicación (ROOFTOP, APPROXIMATE, etc.)
 * @customfunction
 */
function PRECISION_GOOGLE(direccion) {
  if (!direccion) return "Dirección vacía";
  
  try {
    // Llamamos al servicio de Geocodificación avanzado
    var respuesta = Maps.newGeocoder().geocode(direccion);
    
    // Verificamos si Google encontró resultados
    if (respuesta.status === 'OK' && respuesta.results.length > 0) {
      // Extraemos el "location_type" del primer resultado
      var locationType = respuesta.results[0].geometry.location_type;
      return locationType;
    } else {
      return "NO ENCONTRADO";
    }
  } catch (error) {
    return "ERROR: " + error.message;
  }
}