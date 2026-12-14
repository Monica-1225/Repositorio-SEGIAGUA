/**
 * Devuelve la latitud y longitud de una dirección usando Google Maps de forma gratuita.
 * @param {string} direccion La dirección que deseas geocodificar.
 * @return {string} "Latitud, Longitud" del lugar.
 * @customfunction
 */
function GEOCODIFICAR(direccion) {
  if (!direccion) return "Dirección vacía";
  
  try {
    // Llama al servicio de mapas interno de Google
    var respuesta = Maps.newGeocoder().geocode(direccion);
    
    // Verifica si Google encontró resultados
    if (respuesta.status === 'OK' && respuesta.results.length > 0) {
      var latitud = respuesta.results[0].geometry.location.lat;
      var longitud = respuesta.results[0].geometry.location.lng;
      
      return [[latitud , longitud]];
    } else {
      return "No encontrado";
    }
  } catch (error) {
    return "Error: " + error.message;
  }
}