import request from './request';

export const loadCryptoConfigSchema = () => request({ url: '/api/crypto/config/schema', method: 'get' });
export const loadCryptoConfig = () => request({ url: '/api/crypto/config', method: 'get' });
export const saveCryptoConfig = (values) => request({ url: '/api/crypto/config', method: 'put', data: { values } });
export const validateCryptoConfig = (values) => request({ url: '/api/crypto/config/validate', method: 'post', data: { values } });
export const verifyCryptoEnvironment = (options) => request({ url: '/api/crypto/environment/verify', method: 'post', data: options || {} });
export const loadCryptoEnvironmentStatus = () => request({ url: '/api/crypto/environment/status', method: 'get' });
