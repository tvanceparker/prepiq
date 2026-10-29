import * as yup from 'yup';
const timeRegex = /^([01]\d|2[0-3]):[0-5]\d$/;
const serviceTime = () =>
  yup
    .string()
    .nullable()
    .when('is_closed', {
      is: false,
      then: schema =>
        schema
          .required('Opening and closing times are required for an open day.')
          .matches(timeRegex, 'Use HH:MM (24h)'),
      otherwise: schema => schema.notRequired(),
    });
export const tenantInfoSchema = yup.object({
  name: yup.string().trim().required('Name is required'),
  email: yup.string().trim().email('Invalid email').required('Email is required'),
  phone: yup.string().nullable(),
  address: yup.string().nullable(),
  city: yup.string().nullable(),
  state: yup.string().nullable(),
  zip_code: yup.string().nullable(),
  // A closing time at/before opening means next-day close, as in the EOD runner.
  hours_of_operation: yup
    .array()
    .of(
      yup.object({
        day: yup.string().required(),
        is_closed: yup.boolean().required(),
        open_time: serviceTime(),
        close_time: serviceTime(),
      })
    )
    .required(),
});
